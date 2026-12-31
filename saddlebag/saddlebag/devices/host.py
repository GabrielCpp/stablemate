"""What a device says about itself, how it logs in to another one, and which keys it accepts."""

from __future__ import annotations

import getpass
import os
import platform
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from saddlebag.ssh.address import address

LOGIN_S = 60
NO_SERVER = "Connection refused"
ADMINISTRATORS = "S-1-5-32-544"


def ssh_program(name: str = "ssh") -> str:
    """The SSH of the system. On Windows that is Windows' own, because the SSH of Git cannot reach the pipe."""
    if sys.platform != "win32":
        return name
    return str(Path(os.environ["SystemRoot"]) / "System32" / "OpenSSH" / f"{name}.exe")


def _server_folder() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["ProgramData"]) / "ssh"
    return Path("/etc/ssh")


def _bare(line: str) -> str:
    return " ".join(line.split()[:2])


def identity() -> tuple[str, ...]:
    """The public keys this machine's SSH server proves itself with."""
    return tuple(_bare(path.read_text(encoding="utf-8")) for path in sorted(_server_folder().glob("ssh_host_*_key.pub")))


def account() -> str:
    return getpass.getuser()


def name() -> str:
    return platform.node().split(".")[0].lower()


def _run_ssh(command: list[str], timeout: float) -> tuple[int, str, str]:
    """Run an OpenSSH program capturing output in files, avoiding Windows OpenSSH pipe deadlocks."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout, check=False)
        out.seek(0)
        err.seek(0)
        return done.returncode, out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")


def way_back(identity: list[str]) -> str:
    """The address of the machine that logged in to this one, if its own SSH server answers there with ``identity``."""
    caller = os.environ.get("SSH_CONNECTION", "").split(" ")[0]
    if not caller:
        return ""
    with tempfile.TemporaryDirectory(prefix="saddlebag-") as folder:
        known = Path(folder) / "known"
        known.write_text("", encoding="utf-8")
        probe = [
            ssh_program(),
            "-F", "none",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={known}",
            "-o", "PreferredAuthentications=none",
            "-o", "IdentityAgent=none",
            "-o", "IdentityFile=none",
            caller,
        ]
        try:
            _run_ssh(probe, timeout=LOGIN_S)
        except subprocess.TimeoutExpired:
            return ""
        found = {_bare(line.partition(" ")[2]) for line in known.read_text(encoding="utf-8").splitlines() if " " in line}
    return caller if found & set(identity) else ""


def _login(where: str, *options: str) -> str | None:
    quiet = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "IdentityFile=none", *options]
    try:
        code, _, stderr = _run_ssh([ssh_program(), *quiet, where, "exit 0"], timeout=LOGIN_S)
    except subprocess.TimeoutExpired:
        return "no answer in a minute"
    if code == 0:
        return None
    said = stderr.strip().splitlines()
    return said[-1] if said else f"ssh ended with {code}"


def logins(names: list[str]) -> dict[str, str | None]:
    """Log in to each name as an agent would. The value is why it failed, or None."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(names, pool.map(_login, names), strict=True))


def login_to_itself() -> str | None:
    """Why this machine refuses itself a login with the kept key, or None. With no SSH server here, no login can be lost."""
    here = ("-F", "none", "-o", f"IdentityAgent={address()}", "-o", "StrictHostKeyChecking=no", "-o", f"UserKnownHostsFile={os.devnull}")
    failed = _login("localhost", *here)
    return None if failed and failed.endswith(NO_SERVER) else failed


def _accepted() -> Path:
    if sys.platform == "win32":
        shared = _server_folder() / "administrators_authorized_keys"
        groups = subprocess.run(["whoami", "/groups"], capture_output=True, text=True, timeout=LOGIN_S, check=False).stdout
        if ADMINISTRATORS in groups and shared.exists():
            return shared
    return Path.home() / ".ssh" / "authorized_keys"


def _lines() -> list[bytes]:
    path = _accepted()
    return path.read_bytes().splitlines() if path.exists() else []


def _body(public: str) -> bytes:
    return public.split()[1].encode()


def authorize(public: str) -> None:
    """Accept ``public`` for SSH logins to this machine, without duplicating an existing entry."""
    path = _accepted()
    lines = path.read_bytes().splitlines() if path.exists() else []
    if any(_body(public) in line.split() for line in lines):
        return
    if sys.platform == "win32":
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh = not path.exists()
    path.write_bytes(b"\n".join([*lines, public.encode()]) + b"\n")
    if fresh and sys.platform != "win32":
        path.chmod(0o600)


def accept(old: str, new: str) -> bool:
    """Accept ``new`` wherever ``old`` is accepted, with the same limits. False when this machine accepts neither."""
    lines = _lines()
    if any(_body(new) in line.split() for line in lines):
        return True
    kept: list[bytes] = []
    for line in lines:
        kept.append(line)
        if _body(old) in line.split():
            kept.append(line.replace(_bare(old).encode(), _bare(new).encode()))
    if len(kept) == len(lines):
        return False
    _accepted().write_bytes(b"\n".join(kept) + b"\n")
    return True


def refuse(old: str) -> None:
    """Stop accepting ``old``."""
    lines = _lines()
    kept = [line for line in lines if _body(old) not in line.split()]
    if len(kept) < len(lines):
        _accepted().write_bytes(b"\n".join(kept) + b"\n")
