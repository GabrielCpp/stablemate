"""What the start of a phone does before the first thing a book asks of it."""

from __future__ import annotations

import shutil
import subprocess
from types import SimpleNamespace

import pytest

from ostler.book.device import Device


def test_starting_the_reader_has_its_own_time_and_a_read_keeps_the_short_one(monkeypatch: pytest.MonkeyPatch) -> None:
    allowed: list[float] = []

    def reader(timeout: float) -> str:
        if not allowed and timeout < 60:
            raise subprocess.TimeoutExpired("maestro mcp", timeout)
        allowed.append(timeout)
        return '{"children": []}'

    monkeypatch.setenv("ANDROID_SERIAL", "")
    monkeypatch.setattr(shutil, "which", lambda tool: tool)
    monkeypatch.setattr(subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, "device\n", ""))
    monkeypatch.setattr("ostler.book.device.load_harness_module", lambda _name: SimpleNamespace(resident_reader=reader))
    device = Device("com.example.app", timeout=20.0)

    device.start()

    assert device.nodes() == []
    assert allowed[1:] == [20.0]
