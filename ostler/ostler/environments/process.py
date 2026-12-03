"""Run one command, either captured, passed through or with its stderr teed."""

from __future__ import annotations

import os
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


def docker_env() -> dict[str, str]:
    """The environment docker commands run in. Build attestations are off, because their timestamps give an unchanged build a new image id, and a new image id makes compose recreate the container and everything that depends on it."""
    return {**os.environ, "BUILDX_NO_DEFAULT_ATTESTATIONS": "1"}


def run_command(argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run *argv*; `capture=TEE` echoes its stderr line by line as it arrives and returns the last lines of it."""
    if capture != TEE:
        return subprocess.run(list(argv), capture_output=bool(capture), text=True, check=False, input=stdin, env=docker_env())
    tail: deque[str] = deque(maxlen=TEE_LINES)
    with subprocess.Popen(list(argv), stderr=subprocess.PIPE, text=True, env=docker_env(),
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
