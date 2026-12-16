"""A program started with every program it starts in turn, so one call ends them all on any system."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
from typing import Any, TypedDict

WINDOWS = sys.platform == "win32"


class Alone(TypedDict):
    creationflags: int
    start_new_session: bool


def alone() -> Alone:
    """The `Popen` arguments that put a program at the head of a group of its own."""
    return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0), "start_new_session": not WINDOWS}


def end(process: subprocess.Popen[Any], grace: float = 10.0) -> None:
    """Ends a program started `alone` and all it started, and kills what is still there after `grace` seconds."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False, timeout=60)
        process.wait(timeout=grace)
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
