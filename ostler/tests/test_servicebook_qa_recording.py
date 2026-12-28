from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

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


def test_servicebook_recorder_command_emits_proof(tmp_path: Path) -> None:
    spec_dir = tmp_path / "spec"
    rec = ServiceBookQaRecorder(spec_dir, "services.predykt.cli", append=False)
    sid = rec.start_journey("CliRun")
    rec.record_command({"element": "CliRun", "args": ["check"], "exit_code": 0, "stdout": "ok", "stderr": ""})
    rec.finish_journey(sid, "CliRun", ok=True)
    rec.close(ok=True)

    assert _load_check_qa_proof()(spec_dir) == []
