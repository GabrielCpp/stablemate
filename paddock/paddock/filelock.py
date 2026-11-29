"""An exclusive lock on an open file, on every system paddock runs on."""

from __future__ import annotations

import sys
import time
from typing import IO

POLL_SECONDS = 0.2

if sys.platform == "win32":
    import msvcrt

    def try_lock(handle: IO[str]) -> bool:
        """Take the lock if nobody holds it; say whether it was taken."""
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def wait_lock(handle: IO[str]) -> None:
        """Take the lock, waiting while another holder has it."""
        while not try_lock(handle):
            time.sleep(POLL_SECONDS)

    def unlock(handle: IO[str]) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def try_lock(handle: IO[str]) -> bool:
        """Take the lock if nobody holds it; say whether it was taken."""
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def wait_lock(handle: IO[str]) -> None:
        """Take the lock, waiting while another holder has it."""
        fcntl.flock(handle, fcntl.LOCK_EX)

    def unlock(handle: IO[str]) -> None:
        fcntl.flock(handle, fcntl.LOCK_UN)
