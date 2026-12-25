"""Run something on a device: on this machine, or through an SSH login."""

from __future__ import annotations

import base64
import json
import secrets
import subprocess
import sys
import tempfile
import time
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from saddlebag.devices.host import ssh_program
from saddlebag.devices.network import Device, hop_at, literal, operators_config
from saddlebag.devices.places import PYTHON, DeviceError
from saddlebag.ssh.address import address

type System = Literal["unix", "windows"]

SHORT_S = 180.0
LONG_S = 900.0
SSH_FAILED = 255
NOT_LET_IN = "Permission denied"
RESET = b"kex_exchange_identification"
RESET_WAITS_S = (2, 5, 10)
WINDOWS_NAMES = ("MINGW", "MSYS", "CYGWIN")
QUIET = "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'\n"
ONE_PASSWORD = {
    "linux": ".1password/agent.sock",
    "darwin": "Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock",
}


class Unreachable(DeviceError):
    """No login to the device."""


def _last(text: bytes) -> str:
    lines = [line for line in text.decode("utf-8", "replace").splitlines() if line.strip()]
    return lines[-1].strip() if lines else "no reason given"


class Link(ABC):
    """A device that takes commands."""

    system: System

    @abstractmethod
    def run(self, command: Sequence[str], stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        """Run ``command`` in the home folder of the account."""

    @abstractmethod
    def copy(self, data: bytes, to: str) -> None:
        """Write ``data`` to a path under the home folder. SSH on Windows hangs on this much standard input."""

    def script(self, *, unix: str, windows: str) -> str:
        """Run the script that fits the system, and return what it printed."""
        if self.system == "windows":
            encoded = base64.b64encode((QUIET + windows).encode("utf-16-le")).decode()
            command = ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
        else:
            command = ["sh", "-c", unix]
        done = self.run(command, b"", LONG_S)
        if done.returncode != 0:
            raise DeviceError(_last(done.stderr or done.stdout))
        return done.stdout.decode("utf-8", "replace").strip()

    def identity(self) -> tuple[str, ...]:
        """The public keys the SSH server of the device proves itself with, read over a login that is already made."""
        text = self.script(unix="cat /etc/ssh/ssh_host_*_key.pub", windows=r"Get-Content $env:ProgramData\ssh\ssh_host_*_key.pub")
        return tuple(" ".join(line.split()[:2]) for line in text.splitlines())

    def step(self, step: str, **args: object) -> Any:
        """Ask the saddlebag on the device to do one step of ``saddlebag.devices.steps``."""
        request = json.dumps({"step": step, "args": args}).encode()
        done = self.run([PYTHON[self.system], "-m", "saddlebag.devices.steps"], request, SHORT_S)
        try:
            reply = json.loads(done.stdout)
        except ValueError as exc:
            raise DeviceError(f"saddlebag there failed: {_last(done.stderr)}") from exc
        if "error" in reply:
            raise DeviceError(reply["error"])
        return reply["result"]


class LocalLink(Link):
    """The machine this process runs on."""

    system = "windows" if sys.platform == "win32" else "unix"

    def run(self, command: Sequence[str], stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        program = str(Path.home() / command[0]) if command[0] == PYTHON[self.system] else command[0]
        try:
            return subprocess.run([program, *command[1:]], input=stdin, cwd=Path.home(), capture_output=True, timeout=timeout, check=False)
        except FileNotFoundError as exc:
            raise DeviceError("this machine is not set up. Run saddlebag device add --here first") from exc
        except subprocess.TimeoutExpired as exc:
            raise DeviceError(f"{Path(program).name} gave no answer in {timeout:.0f} seconds") from exc

    def copy(self, data: bytes, to: str) -> None:
        (Path.home() / to).write_bytes(data)


def _quoted(word: str) -> str:
    return "'" + word.replace("'", "'\\''") + "'"


class SshLink(Link):
    """Another machine, over one SSH login that every command shares where SSH can share it."""

    def __init__(self, where: str, options: Sequence[str]) -> None:
        self._where, self._options = where, options
        done = self._ssh("uname -s", b"", SHORT_S)
        if done.returncode == SSH_FAILED:
            raise Unreachable(_last(done.stderr))
        found = done.stdout.decode("utf-8", "replace").strip()
        self.system = "windows" if done.returncode != 0 or found.startswith(WINDOWS_NAMES) else "unix"

    def _ssh(self, command: str, stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        login = [ssh_program(), *self._options, self._where, command]
        done = self._start(login, stdin, timeout)
        for wait in RESET_WAITS_S:
            if done.returncode != SSH_FAILED or RESET not in done.stderr:
                break
            time.sleep(wait)
            done = self._start(login, stdin, timeout)
        return done

    def _start(self, command: list[str], stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(command, input=stdin, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise Unreachable("the SSH login gave no answer. Approve it in 1Password, or see that the machine is on") from exc

    def copy(self, data: bytes, to: str) -> None:
        where = f"[{self._where}]" if ":" in self._where else self._where
        with tempfile.TemporaryDirectory(prefix="saddlebag-") as folder:
            file = Path(folder) / "copy"
            file.write_bytes(data)
            done = self._start([ssh_program("scp"), "-q", *self._options, str(file), f"{where}:{to}"], b"", SHORT_S)
        if done.returncode != 0:
            raise DeviceError(f"the copy to the device failed: {_last(done.stderr)}")

    def run(self, command: Sequence[str], stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        words = command if self.system == "windows" else [word if word.startswith(".saddlebag/") else _quoted(word) for word in command]
        done = self._ssh(" ".join(words), stdin, timeout)
        if done.returncode == SSH_FAILED:
            raise Unreachable(_last(done.stderr))
        return done

    def close(self) -> None:
        """End the shared login."""
        subprocess.run([ssh_program(), "-O", "exit", *self._options, self._where], capture_output=True, timeout=SHORT_S, check=False)


class Logins:
    """The SSH logins of one command, made with the operator's own config.

    A device that has the agents' key takes it. A new one takes the operator's key, which 1Password uses for them."""

    def __init__(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="saddlebag-", ignore_cleanup_errors=True)
        self._config = Path(self._folder.name) / "config"
        self._config.write_bytes(operators_config())
        self._open: list[SshLink] = []

    def __enter__(self) -> Logins:
        return self

    def __exit__(self, *_: object) -> None:
        if sys.platform != "win32":
            for link in self._open:
                link.close()
        self._folder.cleanup()

    def _said(self, host: str) -> dict[str, str]:
        """The settings the operator's SSH config gives for ``host``."""
        done = subprocess.run([ssh_program(), "-F", str(self._config), "-G", host], capture_output=True, text=True, timeout=30, check=False)
        if done.returncode != 0:
            raise DeviceError(f"{host} is not a machine ssh can name: {done.stderr.strip()}")
        return {key: value for key, _, value in (line.partition(" ") for line in done.stdout.splitlines())}

    def _jump(self, said: dict[str, str]) -> str:
        """The jump hosts of ``said`` by their addresses, because their names mean nothing on another device."""
        jump = said.get("proxyjump", "none")
        if jump == "none":
            return ""
        hops = [self._said(f"ssh://{hop.removeprefix('ssh://')}") for hop in jump.split(",")]
        addresses = [hop_at(hop["user"], hop["hostname"], int(hop["port"])) for hop in hops]
        return ",".join(filter(None, [self._jump(hops[0]), *addresses]))

    def find(self, host: str, known: Sequence[Device]) -> Device:
        """How to log in to ``host``: as the operator's SSH config says, or as an earlier run did when it says nothing."""
        said = self._said(host)
        name = host.rpartition("@")[2]
        earlier = [device for device in known if device.name == name and device.address]
        if earlier and said["hostname"] == name and "@" not in host:
            return earlier[0]
        return Device(name, said["user"], said["hostname"], int(said["port"]), self._jump(said))

    def to(self, device: Device) -> Link:
        """Log in to ``device``, or Unreachable."""
        options = ["-F", str(self._config), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new"]
        options += ["-o", f"HostName={literal(device.address)}", "-o", f"User={device.user}", "-o", f"Port={device.port}"]
        options += ["-o", "UserKnownHostsFile=~/.ssh/known_hosts ~/.saddlebag/ssh/known-servers"]
        if device.jump and self._said(device.name).get("proxyjump", "none") == "none":
            options += ["-o", f"ProxyJump={device.jump}"]
        try:
            return self._link(device.name, [*options, "-o", f'IdentityAgent="{address()}"', "-o", "IdentitiesOnly=no"])
        except Unreachable as exc:
            if NOT_LET_IN not in str(exc):
                raise
        agent = Path.home() / ONE_PASSWORD.get(sys.platform, "")
        return self._link(device.name, [*options, "-o", f'IdentityAgent="{agent}"'] if agent.is_socket() else options)

    def _link(self, name: str, options: list[str]) -> SshLink:
        if sys.platform != "win32":
            shared = Path.home() / ".saddlebag" / f"link-{secrets.token_hex(6)}"
            shared.parent.mkdir(mode=0o700, exist_ok=True)
            options = [*options, "-o", "ControlMaster=auto", "-o", "ControlPersist=120", "-o", f"ControlPath={shared}"]
        link = SshLink(name, options)
        self._open.append(link)
        return link
