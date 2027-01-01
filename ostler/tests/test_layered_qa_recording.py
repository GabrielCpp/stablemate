import json

from layered_crud_app import CrudApp
from layered_stack import CRUD, MODULE
from ostler.book.cli import main
from ostler.layered import checking
from ostler.layered.play.recording import SessionRecorder
from ostler.layered.play.session import Session
from ostler.qa.report import build_report, render_report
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


def test_layered_session_recorder_shared_video_lists_once_in_report_and_links_each_scenario(tmp_path):
    session = QaSession.create(tmp_path, "run-video", "story-1", {})
    session.write_session_start()
    rec = SessionRecorder(session, scenario_prefix="services.acme.web")
    rec.record_step("Login", "page", "open login", True)
    rec.record_step("Dashboard", "page", "open dashboard", True)

    video = tmp_path / "qa" / "videos" / "session.webm"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"webm-bytes")

    rec.record_browser_media(video, None)
    rec.finish()
    session.close(status="passed")
    session.finalize_log_artifact()

    ledger = [
        json.loads(line)
        for line in (tmp_path / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    video_records = [r for r in ledger if r.get("kind") == "video"]
    assert len(video_records) == 2
    assert [r.get("scenario") for r in video_records] == ["services.acme.web:Login", "services.acme.web:Dashboard"]

    manifest = json.loads((tmp_path / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    assert [a["path"] for a in manifest["artifacts"] if a["kind"] == "video"] == ["qa/videos/session.webm"]

    report = build_report(tmp_path)
    assert [r["path"] for r in report["recordings"]] == ["qa/videos/session.webm"]
    rendered = render_report(report)
    recording_rows = [line for line in rendered.splitlines() if line.startswith("| Recording (`page`) |")]
    assert len(recording_rows) == 1
    assert "qa/videos/session.webm" in recording_rows[0]

    scenarios_section = rendered.split("## Scenarios, step by step", 1)[1]
    login_section = scenarios_section.split("### `services.acme.web:Login`", 1)[1].split("### `services.acme.web:Dashboard`", 1)[0]
    dashboard_section = scenarios_section.split("### `services.acme.web:Dashboard`", 1)[1]
    assert "(qa/videos/session.webm)" in login_section
    assert "(qa/videos/session.webm)" in dashboard_section


def test_layered_session_recorder_video_without_page_scenarios_registers_once(tmp_path):
    session = QaSession.create(tmp_path, "run-video-empty", "story-1", {})
    session.write_session_start()
    rec = SessionRecorder(session, scenario_prefix="services.acme.web")

    video = tmp_path / "qa" / "videos" / "orphan.webm"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"webm-bytes")

    rec.record_browser_media(video, None)
    rec.finish()
    session.close(status="passed")
    session.finalize_log_artifact()

    ledger = [
        json.loads(line)
        for line in (tmp_path / "qa" / "qa-run.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    video_records = [r for r in ledger if r.get("kind") == "video"]
    assert len(video_records) == 1
    assert video_records[0]["path"] == "qa/videos/orphan.webm"

    manifest = json.loads((tmp_path / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    assert [a["path"] for a in manifest["artifacts"] if a["kind"] == "video"] == ["qa/videos/orphan.webm"]

    report = build_report(tmp_path)
    assert [r["path"] for r in report["recordings"]] == ["qa/videos/orphan.webm"]
