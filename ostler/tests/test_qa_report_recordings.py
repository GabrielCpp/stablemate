"""Recording placement and deduplication tests for QA reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ostler.qa.report import build_report, render_report
from qa_report_helpers import (
    STEP_ONE,
    STEP_TWO,
    assert_record,
    scenario_start,
    scenario_stop,
    spec_dir,
    stamped_log,
    start,
    step_record,
    stop,
)
from qa_video_checks import recording_rows


def _video(target: str = "web", *, start_ms: int = 8000, duration: float = 20.0) -> dict[str, Any]:
    return {
        "kind": "video",
        "path": f"qa/videos/{target}.mp4",
        "target": target,
        "mode": "window",
        "actionStartOffsetMs": start_ms,
        "actionEndOffsetMs": start_ms + int(duration * 1000),
        "durationSeconds": duration,
        "width": 1440,
        "height": 900,
        "fps": 30.0,
    }


def _recorded_log() -> list[dict[str, Any]]:
    return [
        start(),
        scenario_start("s", "ac:1", target="web"),
        step_record("s", *STEP_ONE, started_offset_ms=10_400, ended_offset_ms=12_900),
        assert_record("s", 1, "the landing page shows the tree", "ac:1", step=STEP_TWO),
        step_record("s", *STEP_TWO, started_offset_ms=12_900, ended_offset_ms=13_250),
        scenario_stop("s", assertions=1, failures=0),
        _video(),
        stop(),
    ]


def test_a_stamped_step_is_placed_in_the_recording_of_its_target(tmp_path: Path) -> None:
    spec = spec_dir(tmp_path, log=_recorded_log())
    data = build_report(spec)
    steps = data["scenarios"][0]["steps"]
    assert steps[0]["video"] == {"path": "qa/videos/web.mp4", "at": 2.4, "until": 4.9}
    assert steps[1]["video"] == {"path": "qa/videos/web.mp4", "at": 4.9, "until": 5.25}
    assert data["recordings"][0]["actionStartOffsetMs"] == 8000

    text = render_report(data, spec_dir=spec)
    assert "1. **sign in with the provisioned account** — ok — recording [0:02.4–0:04.9](qa/videos/web.mp4#t=2.4)" in text
    assert "`ostler qa frames --spec " in text
    assert "--step s-step-1`" in text
    ac1 = text.split("### ac:1 — PASS", 1)[1]
    assert "_Step: fetch the page tree_ — recording [0:04.9–0:05.2](qa/videos/web.mp4#t=4.9)" in ac1
    assert "| Frames |" in text


def test_a_step_is_not_placed_in_a_recording_it_is_outside_of(tmp_path: Path) -> None:
    log = _recorded_log()
    log[2]["started_offset_ms"], log[2]["ended_offset_ms"] = 1_000, 2_000
    log[4]["started_offset_ms"], log[4]["ended_offset_ms"] = 40_000, 41_000
    data = build_report(spec_dir(tmp_path, log=log))
    assert [step["video"] for step in data["scenarios"][0]["steps"]] == [None, None]
    assert " — recording " not in render_report(data)


def test_a_step_straddling_the_first_frame_is_clamped_to_it(tmp_path: Path) -> None:
    log = _recorded_log()
    log[2]["started_offset_ms"], log[2]["ended_offset_ms"] = 7_000, 9_000
    data = build_report(spec_dir(tmp_path, log=log))
    assert data["scenarios"][0]["steps"][0]["video"] == {"path": "qa/videos/web.mp4", "at": 0.0, "until": 1.0}


def test_an_unstamped_step_or_an_unrecorded_target_has_no_place(tmp_path: Path) -> None:
    log = [*stamped_log()[:-1], _video(), stop()]
    data = build_report(spec_dir(tmp_path, log=log))
    assert all(step["video"] is None for step in data["scenarios"][0]["steps"])
    assert "| Frames |" in render_report(data)
    data = build_report(spec_dir(tmp_path, log=stamped_log()))
    assert "| Frames |" not in render_report(data)


def test_build_report_deduplicates_recordings_by_path_preserving_order_and_metadata(tmp_path: Path) -> None:
    log = [
        start(),
        scenario_start("s1", "ac:1", target="page"),
        assert_record("s1", 1, "first page ok", "ac:1"),
        scenario_stop("s1", assertions=1, failures=0),
        scenario_start("s2", "ac:2", target="page"),
        assert_record("s2", 1, "second page ok", "ac:2"),
        scenario_stop("s2", assertions=1, failures=0),
        {"kind": "video", "target": "page", "path": "qa/videos/shared.webm"},
        {
            "kind": "video",
            "target": "page",
            "path": "qa/videos/shared.webm",
            "scenario": "s1",
            "durationSeconds": 12.0,
            "width": 1280,
            "height": 720,
            "actionStartOffsetMs": 1000,
            "actionEndOffsetMs": 13000,
        },
        {"kind": "video", "target": "page", "path": "qa/videos/shared.webm", "scenario": "s2"},
        {"kind": "video", "target": "mobile", "path": "qa/videos/other.mp4", "scenario": "s3"},
        stop(),
    ]
    data = build_report(spec_dir(tmp_path, log=log))
    assert [r["path"] for r in data["recordings"]] == ["qa/videos/shared.webm", "qa/videos/other.mp4"]
    shared = data["recordings"][0]
    assert shared["target"] == "page"
    assert shared["durationSeconds"] == 12.0
    assert shared["width"] == 1280
    assert shared["height"] == 720
    assert shared["actionStartOffsetMs"] == 1000
    assert shared["actionEndOffsetMs"] == 13000

    text = render_report(data)
    page_rows = recording_rows(text, "page")
    mobile_rows = recording_rows(text, "mobile")
    assert len(page_rows) == 1
    assert len(mobile_rows) == 1
    assert "1280×720 12s" in page_rows[0]
