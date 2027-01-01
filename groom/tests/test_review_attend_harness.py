from __future__ import annotations

import shlex
import threading
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from litestar.testing import TestClient

from groom import app as groom_app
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


def test_recover_orphans_restarts_with_recorded_cli_and_profile(
    env: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, cfg = env
    cfg.write_text(
        PROFILES_TOML
        + '\n[groom.attend]\nmode = "headless"\nlast_mode = "headless"\ncli = "claude"\nprofile = ""\ndeny = []\n'
    )
    run_dir = tmp_path / "run-1"
    run_dir.mkdir()
    gate = run_dir / "gate.md"
    gate.write_text("STATUS: PENDING\n")
    attend_ledger.attend_start(
        "job-orphan-1",
        run_id="run-1",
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

    calls: list[dict[str, Any]] = []
    procs: list[_FakeProc] = []

    def fake_start(prompt: str, **kwargs: Any) -> _FakeProc:
        calls.append({"prompt": prompt, **kwargs})
        proc = _FakeProc(pid=4321)
        procs.append(proc)
        return proc

    monkeypatch.setattr(attend_runner, "start_attendant", fake_start)
    monkeypatch.setattr(attend_transcript, "copy_session", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(attend.procs, "alive", lambda _pid: False)

    try:
        assert attend.recover_orphans() == 1
        assert len(calls) == 1
        assert calls[0]["cli"] == "codex"
        assert calls[0]["profile"] == "codex-fast"
    finally:
        for proc in procs:
            proc.release.set()
            proc.exited.wait(timeout=5.0)


def test_spawn_headless_keeps_pid_and_session_when_callbacks_fire_before_insert(
    env: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, cfg = env
    cfg.write_text(
        PROFILES_TOML
        + '\n[groom.attend]\nmode = "headless"\nlast_mode = "headless"\ncli = "codex"\nprofile = "codex-fast"\ndeny = []\n'
    )
    run_dir = tmp_path / "run-2"
    run_dir.mkdir()
    gate = run_dir / "gate.md"
    gate.write_text("STATUS: PENDING\n")
    job = attend.AttendJob(
        job_id="job-race-1",
        run_id="run-2",
        kind="gate",
        workflow="wf",
        run_dir=str(run_dir),
        workspace=str(tmp_path),
        created_at=100.0,
        gate_path=str(gate),
        question="approve?",
    )

    callbacks: dict[str, Callable[..., None]] = {}
    procs: list[_FakeProc] = []
    real_start = attend_ledger.attend_start

    def fake_start_attendant(
        _prompt: str,
        *,
        job_id: str,
        on_pid: Callable[[int], None],
        on_session_id: Callable[[str], None],
        **_kwargs: Any,
    ) -> _FakeProc:
        callbacks["on_pid"] = on_pid
        callbacks["on_session_id"] = on_session_id
        if attend_ledger.attend_get(job_id) is not None:
            on_pid(4242)
            on_session_id("codex-early-99")
        proc = _FakeProc(pid=None, session_id="")
        procs.append(proc)
        return proc

    def wrapped_attend_start(job_id: str, **kwargs: Any) -> None:
        if callbacks:
            callbacks["on_pid"](4242)
            callbacks["on_session_id"]("codex-early-99")
        real_start(job_id, **kwargs)

    monkeypatch.setattr(attend_runner, "start_attendant", fake_start_attendant)
    monkeypatch.setattr(attend_ledger, "attend_start", wrapped_attend_start)
    monkeypatch.setattr(attend_transcript, "copy_session", lambda *_args, **_kwargs: 0)

    try:
        attend.spawn_headless(job)
        row = attend_ledger.attend_get("job-race-1")
        assert row is not None
        assert row["pid"] == 4242
        assert "codex-early-99" in row["session_ids"]
    finally:
        for proc in procs:
            proc.release.set()
            proc.exited.wait(timeout=5.0)


def test_resume_command_quotes_workspace_with_spaces() -> None:
    cmd = attend_transcript.resume_command("codex", "sess-1", "/tmp/my repo")
    cd_part, cli_part = cmd.split(" && ", 1)
    assert shlex.split(cd_part) == ["cd", "/tmp/my repo"]
    assert shlex.split(cli_part) == ["codex", "resume", "sess-1"]


def test_toggle_attend_does_not_persist_mismatched_env_profile(
    env: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tmp_path, cfg = env
    monkeypatch.setenv("GROOM_ATTEND_PROFILE", "codex-fast")
    with TestClient(app=groom_app.create_app()) as client:
        client.post("/api/settings/attend", json={"enabled": False})
    saved = tomllib.loads(cfg.read_text()).get("groom", {}).get("attend", {})
    assert not (saved.get("cli") == "claude" and saved.get("profile") == "codex-fast")
