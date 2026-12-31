"""The SSH config and the known servers that let one device log in to the others."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from saddlebag.ssh import address

INCLUDE = b"Include ~/.saddlebag/ssh/config"
MINE = "# This device: "
LISTED = "# Machine: "
HEADER = "# Written by saddlebag device add, which replaces it on each run."
KNOWN = "~/.saddlebag/ssh/known-servers"
SSH_PORT = 22


@dataclass(frozen=True)
class Device:
    """One machine of the operator, and how the others log in to it. With no address, it accepts no login.

    ``since`` is when it was added, or when it was taken out if it is ``gone``."""

    name: str
    user: str = ""
    address: str = ""
    port: int = SSH_PORT
    jump: str = ""
    identity: tuple[str, ...] = ()
    since: float = 0
    gone: bool = False

    def record(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def of(cls, record: dict[str, Any]) -> Device:
        fields: dict[str, Any] = {**record, "identity": tuple(record["identity"])}
        return cls(**fields)

    def is_same_machine(self, other: Device) -> bool:
        return self.name == other.name or bool(set(self.identity) & set(other.identity))


@dataclass(frozen=True)
class Network:
    """What one device knows: its own name, and the other devices, also the ones that accept no login or are gone."""

    me: str = ""
    others: tuple[Device, ...] = ()


def newest(devices: Iterable[Device]) -> list[Device]:
    """The latest word on each machine. Of two as late, the first one counts."""
    latest: list[Device] = []
    for device in sorted(devices, key=lambda device: -device.since):
        if not any(device.is_same_machine(other) for other in latest):
            latest.append(device)
    return latest


def _known_name(host: str, port: int) -> str:
    return host if port == SSH_PORT else f"[{host}]:{port}"


def _block(name: str, options: dict[str, str]) -> str:
    socket = address.WINDOWS_PIPE if os.name == "nt" else "~/.saddlebag/ssh/agent.sock"
    shared = {"IdentityAgent": socket, "UserKnownHostsFile": f"{KNOWN} ~/.ssh/known_hosts"}
    return "\n".join([f"Host {name}", *(f"  {key} {value}" for key, value in {**options, **shared}.items() if value)])


def literal(host: str) -> str:
    """An address as ``HostName`` takes it, where a percent sign starts a token."""
    return host.replace("%", "%%")


def hop_at(user: str, host: str, port: int) -> str:
    """A jump host as ``ProxyJump`` takes it."""
    return f"{user}@{f'[{host}]' if ':' in host else host}:{port}"


def _hop_address(hop: str) -> str:
    return hop.rpartition("@")[2].rpartition(":")[0].strip("[]")


def _known() -> Path:
    return address.config().with_name("known-servers")


def _operators() -> Path:
    return Path.home() / ".ssh" / "config"


def _write(path: Path, data: bytes) -> None:
    if sys.platform == "win32":
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh = not path.exists()
    path.write_bytes(data)
    if fresh and sys.platform != "win32":
        path.chmod(0o600)


def _without_include() -> bytes:
    path = _operators()
    text = path.read_bytes() if path.exists() else b""
    return b"".join(line for line in text.splitlines(keepends=True) if line.strip() != INCLUDE)


def write(network: Network) -> None:
    """Write both files, and make the operator's SSH config read them first."""
    blocks: list[str] = []
    known: list[str] = []
    listed = [f"{LISTED}{json.dumps(device.record())}" for device in network.others]
    reached = [device for device in network.others if device.address and not device.gone]
    for device in reached:
        port = "" if device.port == SSH_PORT else str(device.port)
        blocks.append(_block(device.name, {"HostName": literal(device.address), "User": device.user, "Port": port, "ProxyJump": device.jump}))
        known.extend(f"{_known_name(device.address, device.port)} {key}" for key in device.identity)
    hops = {_hop_address(hop) for device in reached for hop in device.jump.split(",") if hop}
    blocks.extend(_block(hop, {"StrictHostKeyChecking": "accept-new"}) for hop in sorted(hops))
    _write(address.config(), "\n\n".join(["\n".join([HEADER, f"{MINE}{network.me}", *listed]), *blocks, ""]).encode())
    _write(_known(), ("\n".join(known) + "\n").encode() if known else b"")
    if sys.platform == "win32":
        # Python 3.12+ mkdir(mode=0o700) adds OWNER RIGHTS (S-1-3-4), which Win32-OpenSSH rejects on config files.
        subprocess.run(["icacls", str(address.config().parent), "/reset", "/T"], capture_output=True, timeout=60, check=False)
    _write(_operators(), INCLUDE + b"\n" + _without_include())
    _windows_git(use=True)


def read() -> Network:
    """The network as the files of this device state it."""
    if not address.config().exists():
        return Network()
    lines = address.config().read_text(encoding="utf-8").splitlines()
    me = next((line.removeprefix(MINE) for line in lines if line.startswith(MINE)), "")
    others = [Device.of(json.loads(line.removeprefix(LISTED))) for line in lines if line.startswith(LISTED)]
    return Network(me, tuple(others))


def forget() -> None:
    """Take both files and the config line off this device."""
    address.config().unlink(missing_ok=True)
    _known().unlink(missing_ok=True)
    if _operators().exists():
        _write(_operators(), _without_include())
    _windows_git(use=False)


def operators_config() -> bytes:
    """The operator's SSH config without saddlebag's part, so a login with it uses their own keys and not the kept key."""
    return _without_include()


GIT = {
    "core.sshCommand": "C:/Windows/System32/OpenSSH/ssh.exe",
    "gpg.ssh.program": "C:/Windows/System32/OpenSSH/ssh-keygen.exe",
}
WSL_GIT = {
    "core.sshCommand": "cd /mnt/c && /mnt/c/Windows/System32/OpenSSH/ssh.exe",
    "ssh.variant": "ssh",
}


def _git(git: list[str], settings: dict[str, str], *, use: bool) -> None:
    for name, value in settings.items():
        change = [name, value] if use else ["--unset", name, f"^{value}$"]
        subprocess.run([*git, "config", "--global", *change], capture_output=True, timeout=60, check=False)


def _windows_git(*, use: bool) -> None:
    """Point Git, and Git in each WSL, at the SSH of Windows, the only one that reaches the pipe."""
    if os.name != "nt":
        return
    import shutil

    if shutil.which("git"):
        _git(["git"], GIT, use=use)
    if not shutil.which("wsl"):
        return
    listed = subprocess.run(["wsl", "--list", "--quiet"], capture_output=True, timeout=60, check=False)
    if listed.returncode != 0:
        return
    for distribution in listed.stdout.decode("utf-16-le", "replace").split():
        there = ["wsl", "--distribution", distribution, "--exec"]
        if subprocess.run([*there, "git", "--version"], capture_output=True, timeout=120, check=False).returncode == 0:
            _git([*there, "git"], WSL_GIT, use=use)
