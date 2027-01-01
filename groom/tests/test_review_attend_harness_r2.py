from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from groom import attend, attend_ledger, attend_runner, attend_transcript, state, store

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
"""


class _FakeProc:
    def __init__(self, pid: int | None = None, session_id: str = "") -> None:
        self.pid = pid
        self.session_id = session_id
        self.release = threading.Event()
        self.exited = threading.Event()

    def wait(self) -> int:
        self.release.wait(timeout=5.0)
        self.exited.set()
        return 0


class _FakeClaudeBackend:
    def __init__(self, emitted_session_id: str) -> None:
        self._emitted_session_id = emitted_session_id

    def run_turn(
        self,
        _prompt: str,
        _node_id: str,
        sid_path: Path,
        **_kwargs: Any,
    ) -> str:
        sid_path.write_text(self._emitted_session_id, encoding="utf-8")
        return "done"


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text(PROFILES_TOML)
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("WORKHORSE_CONFIG", raising=False)
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    for name in ("GROOM_ATTEND", "GROOM_ATTEND_CLI", "GROOM_ATTEND_PROFILE", "GROOM_ATTEND_DENY"):
        monkeypatch.delenv(name, raising=False)
    store.reset()
    yield tmp_path, cfg
    state.WORKFLOWS.clear()
    store.reset()


def test_recover_orphans_keeps_pid_when_on_pid_fires_and_proc_pid_is_none(
    env: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, cfg = env
    cfg.write_text(
        PROFILES_TOML
        + '\n[groom.attend]\nmode = "headless"\nlast_mode = "headless"\ncli = "codex"\nprofile = "codex-fast"\ndeny = []\n'
    )
    run_dir = tmp_path / "run-orphan-pid"
    run_dir.mkdir()
    gate = run_dir / "gate.md"
    gate.write_text("STATUS: PENDING\n")
    attend_ledger.attend_start(
        "job-orphan-pid",
        run_id="run-orphan-pid",
        workflow="wf",
        run_dir=str(run_dir),
        workspace=str(tmp_path),
        kind="gate",
        gate_path=str(gate),
        session_id="codex-old-1",
        pid=999999,
        cli="codex",
        profile="codex-fast",
    )

    procs: list[_FakeProc] = []

    def fake_start(
        _prompt: str,
        *,
        on_pid: Callable[[int], None],
        **_kwargs: Any,
    ) -> _FakeProc:
        on_pid(4321)
        proc = _FakeProc(pid=None)
        procs.append(proc)
        return proc

    monkeypatch.setattr(attend_runner, "start_attendant", fake_start)
    monkeypatch.setattr(attend_transcript, "copy_session", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(attend.procs, "alive", lambda _pid: False)

    try:
        assert attend.recover_orphans() == 1
        row = attend_ledger.attend_get("job-orphan-pid")
        assert row is not None
        assert row["pid"] == 4321
    finally:
        for proc in procs:
            proc.release.set()
            proc.exited.wait(timeout=5.0)


def test_spawn_headless_claude_does_not_record_ghost_session_id(
    env: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, cfg = env
    cfg.write_text(
        PROFILES_TOML
        + '\n[groom.attend]\nmode = "headless"\nlast_mode = "headless"\ncli = "claude"\nprofile = "claude-deep"\ndeny = []\n'
    )
    run_dir = tmp_path / "run-claude-sid"
    run_dir.mkdir()
    gate = run_dir / "gate.md"
    gate.write_text("STATUS: PENDING\n")
    job = attend.AttendJob(
        job_id="job-claude-sid",
        run_id="run-claude-sid",
        kind="gate",
        workflow="wf",
        run_dir=str(run_dir),
        workspace=str(tmp_path),
        created_at=100.0,
        gate_path=str(gate),
        question="approve?",
    )

    monkeypatch.setattr(attend_runner, "get_backend", lambda _cli: _FakeClaudeBackend("claude-real-99"))
    monkeypatch.setattr(attend_transcript, "copy_session", lambda *_args, **_kwargs: 0)

    attend.spawn_headless(job)
    deadline = time.monotonic() + 5.0
    row = attend_ledger.attend_get("job-claude-sid")
    while time.monotonic() < deadline and (row is None or row.get("status") != attend_ledger.ATTEND_COMPLETED):
        time.sleep(0.02)
        row = attend_ledger.attend_get("job-claude-sid")

    assert row is not None
    assert row["status"] == attend_ledger.ATTEND_COMPLETED
    assert row["session_ids"] == ["claude-real-99"], "ghost session id recorded"
