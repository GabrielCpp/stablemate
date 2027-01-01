"""Session recording and subagent support tests for agent backends."""

from __future__ import annotations

from pathlib import Path

from workhorse.runner import failure
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.backends.registry import get_backend


def test_record_session_start_skips_an_unchanged_id_and_a_missing_path(tmp_path: Path):
    sidp = tmp_path / ".session_id"
    failure.record_session_start(None, "x")
    failure.record_session_start(sidp, None)
    assert not sidp.exists()
    failure.record_session_start(sidp, "x")
    before = sidp.stat().st_mtime_ns
    failure.record_session_start(sidp, "x")
    assert sidp.stat().st_mtime_ns == before
    assert sidp.read_text() == "x"


def test_each_backend_says_whether_its_cli_takes_subagents():
    expected = {
        "claude": True,
        "codex": True,
        "opencode": True,
        "copilot": False,
    }
    assert {name: get_backend(name).supports_subagents for name in expected} == expected
    assert NullBackend().supports_subagents is False
