from __future__ import annotations

from pathlib import Path
from typing import Any

from test_otel import _event, _telemetry
from workhorse import otel
from workhorse.runner.failure import record_session_start


def test_turn_active_level_reports_session_id_only_after_turn_session_and_clears_on_turn_end():
    t, _, _, _ = _telemetry()
    t.record_event(_event("impl", 1, "enter"))
    t.turn_start("impl", "opus", "high", 3600.0)

    before = t._levels()["workhorse.turn.active"]
    assert before[0] == 1
    assert "session_id" not in before[1]

    t.turn_session("ses_live_001")
    during = t._levels()["workhorse.turn.active"]
    assert during[0] == 1
    assert during[1]["session_id"] == "ses_live_001"

    t.turn_end()
    after = t._levels()["workhorse.turn.active"]
    assert after[0] == 0
    assert "session_id" not in after[1]

    t.turn_start("impl", "opus", "high", 3600.0)
    restarted = t._levels()["workhorse.turn.active"]
    assert restarted[0] == 1
    assert "session_id" not in restarted[1]


def test_record_session_start_notifies_otel_even_without_path_or_on_resumed_session(
    tmp_path: Path, monkeypatch: Any
):
    seen: list[str] = []
    monkeypatch.setattr(otel, "turn_session", seen.append)

    record_session_start(None, "ses_no_path")
    assert seen == ["ses_no_path"]

    sid_file = tmp_path / "session_id"
    sid_file.write_text("ses_resumed", encoding="utf-8")
    record_session_start(sid_file, "ses_resumed")
    assert seen == ["ses_no_path", "ses_resumed"]

    record_session_start(sid_file, "")
    record_session_start(sid_file, None)
    assert seen == ["ses_no_path", "ses_resumed"]
