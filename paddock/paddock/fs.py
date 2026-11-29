"""Remove a folder, and replace or read a file another process may hold, on every system paddock runs on."""

from __future__ import annotations

import os
import shutil
import stat
import time
from collections.abc import Callable
from pathlib import Path

HELD_WAIT_SECONDS = 5.0
HELD_POLL_SECONDS = 0.02


def _writable_then_retry(retry: Callable[[str], object], path: str, error: BaseException) -> None:
    if not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    _ = retry(path)


def _writable_then_retry_quiet(retry: Callable[[str], object], path: str, error: BaseException) -> None:
    try:
        _writable_then_retry(retry, path, error)
    except OSError:
        return


def remove_tree(path: Path, *, ignore_errors: bool = False) -> None:
    """Remove *path* and what it holds, read-only files included.

    Windows refuses to delete a read-only file, and git writes its objects read-only.
    """
    if ignore_errors:
        if path.exists() or path.is_symlink():
            shutil.rmtree(path, onexc=_writable_then_retry_quiet)
        return
    shutil.rmtree(path, onexc=_writable_then_retry)


def replace(staged: Path, path: Path) -> None:
    """Move *staged* over *path* in one step, waiting out a reader that holds *path* open.

    Windows refuses the move while another handle has the target open.
    """
    deadline = time.monotonic() + HELD_WAIT_SECONDS
    while True:
        try:
            os.replace(staged, path)
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(HELD_POLL_SECONDS)
        else:
            return


def read_text(path: Path) -> str:
    """The text of *path*, waiting out a writer that is moving a new copy over it.

    Windows refuses the read while that move is under way.
    """
    deadline = time.monotonic() + HELD_WAIT_SECONDS
    while True:
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(HELD_POLL_SECONDS)
