from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from ostler.book.journey import JourneyResult, StepResult
from ostler.book.qa_record import BookQaRecorder


def _fake_step(text: str, *, ok: bool = True, status: int = 200, body: object = None, shot: str = "") -> StepResult:
    inner = SimpleNamespace(reply=SimpleNamespace(status=status, body=body, location=""))
    return StepResult(inner, None, None, (), (), ok, "" if ok else "boom", text=text, shot=shot)


def test_book_qa_recorder_emits_page_and_call_proof_and_appends(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()

    api_rec = BookQaRecorder(spec_dir, "services.api", append=False)
    api_surface = SimpleNamespace(name="api")
    assert api_rec.prepare_surface(api_surface) == "call"
    sid_api = api_rec.start_journey("CreateReport", "call")
    api_result = JourneyResult(cast(Any, SimpleNamespace(title=lambda: "CreateReport")), "api")
    api_result.steps.append(_fake_step("POST /reports", status=201, body={"id": "r1"}))
    api_rec.finish_journey(sid_api, "call", api_result)
    api_rec.close(ok=True)

    web_rec = BookQaRecorder(spec_dir, "services.web", append=True)
    video_path = web_rec.videos_dir / "EditReport.webm"
    trace_path = web_rec.traces_dir / "EditReport.zip"
    shot_path = web_rec.screenshots_dir / "services.web.EditReport-end.png"
    video_path.write_bytes(b"video")
    trace_path.write_bytes(b"trace")
    shot_path.write_bytes(b"png")

    class FakeBrowser:
        def __init__(self) -> None:
            self.video_dir: str | None = None
            self.trace_dir: str | None = None
            self.screenshot_dir: str | None = None
            self.last_trace = str(trace_path)

        def screenshot(self, label: str = "") -> str:
            return str(shot_path)

    web_surface = SimpleNamespace(name="web", browser=FakeBrowser())
    assert web_rec.prepare_surface(web_surface) == "page"
    assert web_surface.browser.video_dir == str(web_rec.videos_dir)
    assert web_surface.browser.trace_dir == str(web_rec.traces_dir)
    assert web_surface.browser.screenshot_dir == str(web_rec.screenshots_dir)

    sid_web = web_rec.start_journey("EditReport", "page")
    web_result = JourneyResult(cast(Any, SimpleNamespace(title=lambda: "EditReport")), "web")
    web_result.video = str(video_path)
    web_result.steps.append(_fake_step("click Save"))
    final_shot = web_rec.capture_final_screenshot(web_surface, sid_web)
    web_rec.finish_journey(sid_web, "page", web_result, final_shot=final_shot, trace_path=web_rec.trace_path_of(web_surface))
    web_rec.close(ok=True)

    evidence = json.loads((spec_dir / "qa-evidence.json").read_text(encoding="utf-8"))
    assert evidence["overall"] == "Pass"
    assert [row["id"] for row in evidence["criteria"]] == ["services.api.CreateReport", "services.web.EditReport"]

    records = [json.loads(line) for line in (spec_dir / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines() if line.strip()]
    kinds_by_scenario: dict[str, set[str]] = {}
    for rec in records:
        if rec.get("path") and rec.get("scenario"):
            kinds_by_scenario.setdefault(rec["scenario"], set()).add(rec["kind"])
    assert "http-trace" in kinds_by_scenario["services.api.CreateReport"]
    assert {"video", "playwright-trace", "screenshot"} <= kinds_by_scenario["services.web.EditReport"]

    video_records = [rec for rec in records if rec.get("kind") == "video"]
    assert len(video_records) == 1
    assert video_records[0]["scenario"] == "services.web.EditReport"
    video_rel = video_records[0]["path"]

    manifest = json.loads((spec_dir / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    manifest_videos = [item["path"] for item in manifest["artifacts"] if item["kind"] == "video"]
    assert manifest_videos == [video_rel]

    report_md = (spec_dir / "qa-report.md").read_text(encoding="utf-8")
    recording_rows = [line for line in report_md.splitlines() if line.startswith("| Recording (`page`) |")]
    assert len(recording_rows) == 1
    assert video_rel in recording_rows[0]
    scenarios_section = report_md.split("## Scenarios, step by step", 1)[1]
    assert f"({video_rel})" in scenarios_section
