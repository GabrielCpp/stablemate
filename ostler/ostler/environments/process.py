"""Run one command, either captured, passed through or with its stderr teed."""

from __future__ import annotations

import subprocess
import sys
from collections import deque
from collections.abc import Sequence
from typing import Protocol

TEE = "tee"
TEE_LINES = 50


class Runner(Protocol):
    """Runs one command and returns its outcome, so a test can stand in for docker."""

    def __call__(
        self, argv: Sequence[str], *, capture: bool | str, stdin: str | None = None,
    ) -> subprocess.CompletedProcess[str]: ...


def run_command(argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run *argv*; `capture=TEE` echoes its stderr line by line as it arrives and returns the last lines of it."""
    if capture != TEE:
        return subprocess.run(list(argv), capture_output=bool(capture), text=True, check=False, input=stdin)
    tail: deque[str] = deque(maxlen=TEE_LINES)
    with subprocess.Popen(list(argv), stderr=subprocess.PIPE, text=True,
                          stdin=subprocess.PIPE if stdin is not None else None) as child:
        if stdin is not None and child.stdin is not None:
            child.stdin.write(stdin)
            child.stdin.close()
        assert child.stderr is not None
        for line in child.stderr:
            sys.stderr.write(line)
            sys.stderr.flush()
            tail.append(line)
    return subprocess.CompletedProcess(child.args, child.returncode, "", "".join(tail))
