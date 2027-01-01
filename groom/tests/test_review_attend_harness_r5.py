from __future__ import annotations

import threading
import tomllib
from pathlib import Path
from typing import Any

import _attend_harness_support as harness
import pytest
from litestar.testing import TestClient

from groom import app as groom_app
from groom import attend, attend_ledger, attend_runner, store

CONFIG_TOML = """\
config_version = 2

[profiles.codex-fast]
cli = "codex"

[groom.attend]
mode = "headless"
last_mode = "headless"
cli = "codex"
profile = "codex-fast"
deny = []
"""


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return harness.isolate_config(tmp_path, monkeypatch, CONFIG_TOML)


def test_stop_before_on_pid_kills_late_process_and_leaves_stopped_row_pidless(
    env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_on_pid: list[Any] = []
    killed_pids: list[int | None] = []
    release_wait = threading.Event()

    class _DelayedHandle:
        def __init__(self) -> None:
            self.pid: int | None = None
            self.session_id = ""
            self.returncode: int | None = 0

        def wait(self) -> int | None:
            release_wait.wait(timeout=5.0)
            return self.returncode

    def _fake_start_attendant(*args: Any, **kwargs: Any) -> _DelayedHandle:
        captured_on_pid.append(kwargs["on_pid"])
        return _DelayedHandle()

    monkeypatch.setattr(attend_runner, "start_attendant", _fake_start_attendant)
    monkeypatch.setattr(attend.procs, "kill_group", killed_pids.append)
    monkeypatch.setattr(attend, "release", lambda run_id: None)
    monkeypatch.setattr(attend.live, "mark_fleet_threadsafe", lambda: None)

    job = attend.AttendJob(
        job_id="job-stop-race",
        run_id="run-stop-race",
        kind="event",
        workflow="demo",
        run_dir=str(env.parent),
        workspace=str(env.parent),
        created_at=1000.0,
        failure_class="stop race",
        node="step",
    )

    try:
        attend.spawn_headless(job)
        assert len(captured_on_pid) == 1
        assert attend.stop(job.job_id) is True

        captured_on_pid[0](42424)
        row = attend_ledger.attend_get(job.job_id)
        assert row is not None
        assert row["status"] == attend_ledger.ATTEND_COMPLETED
        assert row["released_state"] == "stopped"
        assert row["pid"] is None
        assert 42424 in killed_pids
    finally:
        release_wait.set()
        store.reset()


def test_post_attend_settings_rejects_non_string_profile_without_clearing_saved_profile(
    env: Path,
) -> None:
    try:
        with TestClient(app=groom_app.create_app()) as client:
            resp = client.post("/api/settings/attend", json={"cli": "codex", "profile": False})
        assert resp.status_code == 422
        saved = tomllib.loads(env.read_text(encoding="utf-8"))["groom"]["attend"]
        assert saved["profile"] == "codex-fast"
    finally:
        harness.reset_env()
