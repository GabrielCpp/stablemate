"""Kill what a round left running."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import psutil

logger = logging.getLogger(__name__)

GRACE_SECONDS = 5.0



@dataclass(frozen=True, slots=True)
class Survivor:
    """One process the round left behind, as it looked when the reaper found it."""

    pid: int
    cmdline: str

    def __str__(self) -> str:
        return f"pid {self.pid}: {self.cmdline}"


def _standing(stage: Path, exclude: frozenset[int]) -> list[tuple[psutil.Process, Survivor]]:
    root = stage.resolve()
    found: list[tuple[psutil.Process, Survivor]] = []
    for proc in psutil.process_iter(["cwd", "cmdline"]):
        if proc.pid in exclude or proc.pid == os.getpid():
            continue
        where = proc.info["cwd"]
        if not where:
            continue
        try:
            cwd = Path(where).resolve()
        except OSError:
            continue
        if cwd == root or root in cwd.parents:
            cmdline = " ".join(part for part in proc.info["cmdline"] or [] if part) or "<gone>"
            found.append((proc, Survivor(pid=proc.pid, cmdline=cmdline)))
    return found


def survivors(stage: Path, *, exclude: frozenset[int] = frozenset()) -> list[Survivor]:
    """Every live process whose working directory is inside `stage`."""
    return [survivor for _, survivor in _standing(stage, exclude)]


def reap(stage: Path, *, exclude: frozenset[int] = frozenset()) -> list[Survivor]:
    """Terminate everything still standing in `stage`; return what was there."""
    standing = _standing(stage, exclude)
    asked: list[psutil.Process] = []
    for proc, survivor in standing:
        logger.warning("round left a process running, terminating — %s", survivor)
        try:
            proc.terminate()
        except psutil.Error:
            continue
        asked.append(proc)

    _, pending = psutil.wait_procs(asked, timeout=GRACE_SECONDS)
    for proc in pending:
        logger.warning("pid %d ignored the request to stop for %.0fs, killing", proc.pid, GRACE_SECONDS)
        try:
            proc.kill()
        except psutil.Error:
            continue
    return [survivor for _, survivor in standing]
