"""The one settle per workspace: a lock file holding the pid and start time of the run that holds it."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from workhorse_workflows.kit.worktrees import worktree_root

LOCK = "lock.json"


def settle_dir(workspace: str) -> Path:
    """Where the settle of *workspace* keeps its lock and its open questions."""
    return worktree_root() / ".settle" / (workspace or "default")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _holder(path: Path) -> dict | None:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def take(workspace: str, run: str) -> str:
    """Take the workspace's settle lock for *run*; the name of the live run that holds it when it is not free."""
    path = settle_dir(workspace) / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            held = _holder(path)
            if held is not None and held.get("run") != run and _alive(int(held.get("pid", 0))):
                return str(held.get("run", "")) or "another run"
            path.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "started": time.time(), "run": run}, handle)
        return ""


def release(workspace: str, run: str) -> None:
    """Drop the lock when *run* holds it."""
    path = settle_dir(workspace) / LOCK
    held = _holder(path)
    if held is not None and held.get("run") == run:
        path.unlink(missing_ok=True)


__all__ = ["LOCK", "release", "settle_dir", "take"]
