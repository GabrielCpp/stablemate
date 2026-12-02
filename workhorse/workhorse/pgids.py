"""The process groups a run owns: every spawner records its group here, the interrupt handler kills them all."""

from __future__ import annotations

import os
import signal
from pathlib import Path

ENV = "WORKHORSE_PGIDS"
FILE = "pgids"


def arm(run_dir: Path) -> Path:
    """Start an empty registry in ``run_dir`` and export it, so every child process records into it too."""
    path = run_dir / FILE
    path.write_text("")
    os.environ[ENV] = str(path)
    return path


def disarm() -> None:
    """Forget the registry file."""
    os.environ.pop(ENV, None)


def _append(sign: str, pgid: int) -> None:
    path = os.environ.get(ENV)
    if not path or pgid <= 0:
        return
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    except OSError:
        return
    try:
        os.write(fd, f"{sign}{pgid}\n".encode())
    finally:
        os.close(fd)


def record(pgid: int) -> None:
    """Note that ``pgid`` now belongs to the run."""
    _append("+", pgid)


def release(pgid: int) -> None:
    """Note that ``pgid`` is empty, so a recycled id is never killed. A group that still holds a process stays owned."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        _append("-", pgid)
    except OSError:
        pass


def owned(path: Path) -> set[int]:
    """The groups recorded in ``path`` and not released."""
    live: set[int] = set()
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return live
    for line in lines:
        try:
            pgid = int(line[1:])
        except ValueError:
            continue
        if line.startswith("+"):
            live.add(pgid)
        elif line.startswith("-"):
            live.discard(pgid)
    return live


def kill_all(path: Path) -> None:
    """SIGKILL every group the run still owns."""
    for pgid in owned(path):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            pass
