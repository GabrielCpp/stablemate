from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import _attend_support as support
import pytest

from groom import attend, attend_runner, attend_transcript, state, store

PROFILES_TOML = """\
config_version = 2

[profiles.claude-deep]
cli = "claude"

[profiles.claude-deep.powers.high]
model = "claude-opus-4-6"
effort = "high"

[profiles.codex-fast]
cli = "codex"

[profiles.codex-fast.powers.high]
model = "gpt-5.4"
effort = "medium"

[profiles.opencode-pro]
cli = "opencode"
"""


class FakeProc:
    def __init__(self, pid: int | None = None, session_id: str = "") -> None:
        self.pid = pid
        self.session_id = session_id
        self.release = threading.Event()
        self.exited = threading.Event()

    def wait(self) -> int:
        self.release.wait(timeout=5.0)
        self.exited.set()
        return 0


def isolate_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str = PROFILES_TOML) -> Path:
    cfg = tmp_path / "config.toml"
    cfg.write_text(text, encoding="utf-8")
    support.isolate(tmp_path, monkeypatch)
    return cfg


def reset_env() -> None:
    state.WORKFLOWS.clear()
    store.reset()


def make_fake_start(
    procs: list[FakeProc],
    *,
    pid: int | None = 4321,
    calls: list[dict[str, Any]] | None = None,
    fire_on_pid: int | None = None,
) -> Callable[..., FakeProc]:
    def _start(prompt: str, **kwargs: Any) -> FakeProc:
        if calls is not None:
            calls.append({"prompt": prompt, **kwargs})
        if fire_on_pid is not None:
            kwargs["on_pid"](fire_on_pid)
        proc = FakeProc(pid=pid)
        procs.append(proc)
        return proc

    return _start


def patch_recovery(
    monkeypatch: pytest.MonkeyPatch,
    *,
    pid: int | None = 4321,
    calls: list[dict[str, Any]] | None = None,
    fire_on_pid: int | None = None,
) -> list[FakeProc]:
    procs: list[FakeProc] = []
    monkeypatch.setattr(
        attend_runner,
        "start_attendant",
        make_fake_start(procs, pid=pid, calls=calls, fire_on_pid=fire_on_pid),
    )
    monkeypatch.setattr(attend_transcript, "copy_session", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(attend.procs, "alive", lambda _pid: False)
    return procs


def release_procs(procs: list[FakeProc]) -> None:
    for proc in procs:
        proc.release.set()
        proc.exited.wait(timeout=5.0)
