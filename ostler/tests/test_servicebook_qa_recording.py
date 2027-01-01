from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from ostler.servicebook.qa_record import ServiceBookQaRecorder


def _load_check_qa_proof():
    workflows_src = Path(__file__).resolve().parents[2] / "workflows" / "src"
    if str(workflows_src) not in sys.path:
        sys.path.insert(0, str(workflows_src))
    from workhorse_workflows.coder.qa.proof import check_qa_proof

    return check_qa_proof


def test_servicebook_recorder_call_emits_proof(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    rec = ServiceBookQaRecorder(spec_dir, "services.predykt.api", append=False)
    sid = rec.start_journey("ImportFormula")
    rec.record_call({
        "protocol": "http",
        "element": "ImportFormula",
        "address": "http://localhost:8000",
        "route": "POST /v1/import",
        "request": {"name": "demo"},
        "status": 200,
        "body": '{"ok": true}',
    })
    rec.finish_journey(sid, "ImportFormula imports a formula", ok=True)
    rec.close(ok=True)

    evidence = json.loads((spec_dir / "qa-evidence.json").read_text(encoding="utf-8"))
    assert evidence["overall"] == "Pass"
    assert "services.predykt.api.ImportFormula" in [c["id"] for c in evidence["criteria"]]
    assert (spec_dir / "qa-report.md").is_file()
    assert (spec_dir / "qa" / "qa-run.ndjson").is_file()
    assert (spec_dir / "qa" / "run-manifest.json").is_file()
    traces = list((spec_dir / "qa" / "traces").glob("*.http.json"))
    assert len(traces) == 1
    assert traces[0].stat().st_size > 0
    assert _load_check_qa_proof()(spec_dir) == []


def test_servicebook_recorder_page_and_append(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    rec1 = ServiceBookQaRecorder(spec_dir, "services.predykt.api", append=False)
    sid1 = rec1.start_journey("ApiCheck")
    rec1.record_call({"protocol": "http", "element": "ApiCheck", "status": 200, "body": "{}"})
    rec1.finish_journey(sid1, "ApiCheck", ok=True)
    rec1.close(ok=True)

    shot = spec_dir / "qa" / "screenshots" / "web-end.png"
    video = spec_dir / "qa" / "videos" / "web.webm"
    trace = spec_dir / "qa" / "traces" / "web.zip"
    shot.parent.mkdir(parents=True, exist_ok=True)
    video.parent.mkdir(parents=True, exist_ok=True)
    trace.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(b"png")
    video.write_bytes(b"webm")
    trace.write_bytes(b"zip")

    fake_pages = SimpleNamespace(
        has_open_windows=True,
        finish_scenario=lambda safe: (shot, video, trace),
    )

    rec2 = ServiceBookQaRecorder(spec_dir, "services.predykt.web", append=True)
    sid2 = rec2.start_journey("WebFlow")
    rec2.finish_journey(sid2, "WebFlow", ok=True, pages=fake_pages)
    rec2.close(ok=True)

    evidence = json.loads((spec_dir / "qa-evidence.json").read_text(encoding="utf-8"))
    ids = [c["id"] for c in evidence["criteria"]]
    assert "services.predykt.api.ApiCheck" in ids
    assert "services.predykt.web.WebFlow" in ids
    assert _load_check_qa_proof()(spec_dir) == []

    ledger = [
        json.loads(line)
        for line in (spec_dir / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    video_records = [r for r in ledger if r.get("kind") == "video"]
    assert len(video_records) == 1
    assert video_records[0]["scenario"] == sid2
    video_rel = video_records[0]["path"]

    manifest = json.loads((spec_dir / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    assert [a["path"] for a in manifest["artifacts"] if a["kind"] == "video"] == [video_rel]

    report_md = (spec_dir / "qa-report.md").read_text(encoding="utf-8")
    recording_rows = [line for line in report_md.splitlines() if line.startswith("| Recording (`page`) |")]
    assert len(recording_rows) == 1
    assert video_rel in recording_rows[0]
    scenarios_section = report_md.split("## Scenarios, step by step", 1)[1]
    assert f"({video_rel})" in scenarios_section


def test_servicebook_recorder_command_emits_proof(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    rec = ServiceBookQaRecorder(spec_dir, "services.predykt.cli", append=False)
    sid = rec.start_journey("CliRun")
    rec.record_command({"element": "CliRun", "args": ["check"], "exit_code": 0, "stdout": "ok", "stderr": ""})
    rec.finish_journey(sid, "CliRun", ok=True)
    rec.close(ok=True)

    assert _load_check_qa_proof()(spec_dir) == []


class _FakeDriver:
    def __init__(self) -> None:
        self.video_dir: str | None = None
        self.begun: list[str] = []
        self._active: str | None = None

    def begin(self, name: str) -> None:
        self.begun.append(name)
        self._active = name

    def finish(self) -> str:
        if self._active is None or not self.video_dir:
            return ""
        out = Path(self.video_dir) / f"{self._active}.mp4"
        out.write_bytes(b"mp4-bytes")
        self._active = None
        return str(out)

    def picture(self) -> tuple[bytes, float]:
        return b"\x89PNG\r\n\x1a\nfake", 1.0


def _make_fake_apps(kind: str):
    from ostler.servicebook.apps import Apps

    class _FakeApps(Apps):
        def __init__(self) -> None:
            player = SimpleNamespace()
            book = SimpleNamespace(of=lambda _kind: [])
            entry = SimpleNamespace(kind=kind, address=f"{kind}://acme")
            super().__init__(cast(Any, player), cast(Any, book), cast(Any, entry))
            self.starts = 0
            self.driver = _FakeDriver()

        def _started(self) -> _FakeDriver:
            self.starts += 1
            return self.driver

    return _FakeApps()


def test_servicebook_recorder_mobile_reuses_window_and_emits_video_and_screenshot(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    pages = _make_fake_apps("mobile")
    rec = ServiceBookQaRecorder(spec_dir, "services.acme.mobile", append=False)
    rec.prepare_pages(pages)

    # Journey 1: lazy _started() happens after start_journey on first window() call
    sid1 = rec.start_journey("SignInJourney", pages=pages)
    assert pages.starts == 0
    pages.window(None)
    assert pages.starts == 1
    rec.finish_journey(sid1, "SignInJourney signs in", ok=True, pages=pages)

    # Journey 2: window is already open, must reuse driver without calling _started() again
    sid2 = rec.start_journey("TabsJourney", pages=pages)
    assert pages.starts == 1
    pages.window(None)
    assert pages.starts == 1
    rec.finish_journey(sid2, "TabsJourney switches tabs", ok=True, pages=pages)
    rec.close(ok=True)

    assert len(pages.driver.begun) == 2
    assert pages.has_open_windows

    ledger = [
        json.loads(line)
        for line in (spec_dir / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    starts = [r for r in ledger if r.get("kind") == "scenario_start"]
    assert [s["target"] for s in starts] == ["mobile", "mobile"]
    assert [s["driver"] for s in starts] == ["servicebook-mobile", "servicebook-mobile"]
    kinds = {r.get("kind") for r in ledger if r.get("path")}
    assert "screenshot" in kinds
    assert "video" in kinds
    assert "playwright-trace" not in kinds
    video_records = [r for r in ledger if r.get("kind") == "video"]
    assert len(video_records) == 2
    assert len({r["path"] for r in video_records}) == 2
    report_md = (spec_dir / "qa-report.md").read_text(encoding="utf-8")
    recording_rows = [line for line in report_md.splitlines() if line.startswith("| Recording (`mobile`) |")]
    assert len(recording_rows) == 2
    assert _load_check_qa_proof()(spec_dir) == []


def test_servicebook_recorder_desktop_emits_desktop_target_proof(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    pages = _make_fake_apps("desktop")
    rec = ServiceBookQaRecorder(spec_dir, "services.acme.desktop", append=False)
    rec.prepare_pages(pages)

    sid = rec.start_journey("LaunchDesktop", pages=pages)
    pages.window(None)
    rec.finish_journey(sid, "LaunchDesktop opens main window", ok=True, pages=pages)
    rec.close(ok=True)

    ledger = [
        json.loads(line)
        for line in (spec_dir / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    starts = [r for r in ledger if r.get("kind") == "scenario_start"]
    assert [s["target"] for s in starts] == ["desktop"]
    assert [s["driver"] for s in starts] == ["servicebook-desktop"]
    video_records = [r for r in ledger if r.get("kind") == "video"]
    assert len(video_records) == 1
    report_md = (spec_dir / "qa-report.md").read_text(encoding="utf-8")
    recording_rows = [line for line in report_md.splitlines() if line.startswith("| Recording (`desktop`) |")]
    assert len(recording_rows) == 1
    assert _load_check_qa_proof()(spec_dir) == []


def test_servicebook_recorder_clears_pending_scenario_when_app_never_opened(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    pages = _make_fake_apps("mobile")
    rec = ServiceBookQaRecorder(spec_dir, "services.acme.mobile", append=False)
    rec.prepare_pages(pages)

    sid = rec.start_journey("ApiOnlyJourney", pages=pages)
    rec.record_call({"protocol": "http", "element": "ApiOnlyJourney", "status": 200, "body": "{}"})
    rec.finish_journey(sid, "ApiOnlyJourney calls api", ok=True, pages=pages)
    rec.close(ok=True)

    assert pages._scenario_name is None
    assert pages.starts == 0
    assert _load_check_qa_proof()(spec_dir) == []
