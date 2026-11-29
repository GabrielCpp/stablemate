"""Process-group reads and kills shared by the attendant and dispatch runners."""

from __future__ import annotations

import os
import signal
import time
from typing import Any


from workhorse._vendor.stablemate_core import proc as core_proc


def kill_group(pid: Any) -> None:
    """Send the group TERM, then KILL, stopping at the first group that is gone."""
    if isinstance(pid, int) and pid > 0:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(pid, sig)
            except OSError:
                break
            time.sleep(0.2)


def alive(pid: Any) -> bool:
    """Whether that pid is still a live, non-zombie process."""
    return isinstance(pid, int) and not isinstance(pid, bool) and core_proc.pid_alive(pid)
