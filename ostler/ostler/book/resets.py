"""What the resets of a surface cost in one run, and whether the world is still as the last reset left it."""

from __future__ import annotations

import time
from dataclasses import dataclass

from ostler.book.surface import Surface


@dataclass
class Resets:
    """What the surface's resets cost in one run, and whether the world is still as the last reset left it."""

    count: int = 0
    seconds: float = 0.0
    clean: bool = False
    _deferred: bool = False

    def reset(self, surface: Surface, *, for_recording: bool = False) -> None:
        began = time.time()
        self.clean = False
        self._deferred = False
        try:
            restore = getattr(surface, "reset_for_recording", None)
            if for_recording and callable(restore):
                restore()
                self._deferred = True
            else:
                surface.reset()
            self.clean = True
        finally:
            self.count += 1
            self.seconds += time.time() - began

    def ensure(self, surface: Surface, *, for_recording: bool = False) -> None:
        if not self.clean or (self._deferred and not for_recording):
            self.reset(surface, for_recording=for_recording)

    def line(self) -> str:
        if not self.count:
            return "resets 0"
        return f"resets {self.count}, {self.seconds:.1f} s ({self.seconds / self.count:.1f} s each)"
