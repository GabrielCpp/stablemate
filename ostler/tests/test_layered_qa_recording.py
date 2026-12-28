import json
from pathlib import Path

from layered_crud_app import CrudApp
from layered_stack import CRUD, MODULE
from ostler.book.cli import main
from ostler.layered import checking
from ostler.layered.play.session import Session
from ostler.qa.report import build_report
from ostler.qa.session import QaSession


def test_session_with_recorder_emits_http_trace_and_command_output(tmp_path):
    session = QaSession.create(tmp_path, "run-1", "story-1", {})
    session.write_session_start()
    played = Session(
        checking.opened(CRUD),
        CRUD,
        CrudApp(""),
        recorder=session,
        scenario_prefix=MODULE,
    ).play()
    assert played.green
    session.close(status="passed")
    session.finalize_log_artifact()

    report = build_report(tmp_path)
    assert report["status"] == "passed"
    assert report["counts"]["scenarios"] > 0
    manifest = json.loads((tmp_path / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    kinds = {item["kind"] for item in manifest["artifacts"]}
    assert "http-trace" in kinds
    assert "command-output" in kinds
    for item in manifest["artifacts"]:
        assert (tmp_path / item["path"]).is_file()
        assert (tmp_path / item["path"]).stat().st_size > 0


def test_run_with_out_writes_qa_session_evidence_and_report(on_a_stack, tmp_path):
    on_a_stack(CrudApp())
    out = tmp_path / "spec"

    assert main(["run", MODULE, "--only", "GetNote", "--out", str(out)]) == 0
    assert (out / "qa" / "qa-run.ndjson").is_file()
    assert (out / "qa" / "run-manifest.json").is_file()
    assert (out / "qa-evidence.json").is_file()
    assert (out / "qa-report.md").is_file()
    assert (out / f"{MODULE.rsplit('.', 1)[-1]}.md").is_file()

    evidence = json.loads((out / "qa-evidence.json").read_text(encoding="utf-8"))
    assert evidence["overall"] == "Pass"
    assert evidence["criteria"]
    assert all(row["evidence"] for row in evidence["criteria"])


def test_run_with_append_qa_keeps_previous_service_scenarios(on_a_stack, tmp_path):
    on_a_stack(CrudApp())
    out = tmp_path / "spec"

    assert main(["run", MODULE, "--only", "GetNote", "--out", str(out)]) == 0
    on_a_stack(CrudApp())
    assert main(["run", MODULE, "--only", "PostNote", "--out", str(out), "--append-qa"]) == 0

    report = build_report(out)
    scenario_ids = {s["id"] for s in report["scenarios"]}
    assert f"{MODULE}:GetNote" in scenario_ids
    assert f"{MODULE}:PostNote" in scenario_ids
