"""The lines a turn writes, read without ever waiting for the end of one."""

from __future__ import annotations

import codecs
import io
import os
from typing import IO


class TurnLines:
    """Whole lines from a pipe, a piece at a time, so a turn stuck inside a line blocks nobody."""

    def __init__(self, stream: IO[str]) -> None:
        assert isinstance(stream, io.TextIOWrapper)
        self._fd = stream.fileno()
        decode = codecs.getincrementaldecoder(stream.encoding)(stream.errors or "strict")
        self._decoder = io.IncrementalNewlineDecoder(decode, translate=True)
        self._begun: list[str] = []
        self.ended = False

    def read(self) -> list[str]:
        """The lines the pipe completes right now, and at its end the last one without its newline."""
        chunk = os.read(self._fd, 64 * 1024)
        self.ended = not chunk
        first, *rest = self._decoder.decode(chunk, final=self.ended).split("\n")
        self._begun.append(first)
        lines: list[str] = []
        for piece in rest:
            lines.append("".join(self._begun) + "\n")
            self._begun = [piece]
        return [*lines, *self.unfinished()] if self.ended else lines

    def unfinished(self) -> list[str]:
        """The line the turn began and did not end, given once: nothing when it began none."""
        last, self._begun = "".join(self._begun), []
        return [last] if last else []
