"""A run's command names its own process as the holder of every environment copy its turns start."""
from __future__ import annotations

import os
from typing import Any

import pytest
import workhorse.cli
from ostler.environments import runtime

from workhorse_workflows.coder.launch.command import main as coder
from workhorse_workflows.okf_book.workflow import main as okf_book


@pytest.mark.parametrize("command", [coder, okf_book], ids=["coder", "okf-book"])
def test_a_copy_started_during_a_run_is_held_by_the_run(command: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    held: list[int | None] = []
    monkeypatch.setenv(runtime.HOLDER_ENV, "1")
    monkeypatch.setattr(workhorse.cli, "main", lambda *_args, **_kwargs: held.append(runtime.holder_from_env()))

    command(["run"])

    assert held == [os.getpid()]
    assert runtime.holder_from_env() == 1
