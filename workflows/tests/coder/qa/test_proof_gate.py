from __future__ import annotations

import json
from pathlib import Path

from coder.qa.test_flow import book, lane, stack
from workhorse_workflows.coder.qa.proof import check_qa_proof

__all__ = ["book", "lane", "stack"]


def _write_evidence(spec_dir: Path, *, overall: str = "Pass", criteria: list[dict] | None = None) -> None:
    (spec_dir / "qa-evidence.json").write_text(
        json.dumps({"overall": overall, "criteria": criteria if criteria is not None else [{"id": "s:E"}]}),
        encoding="utf-8",
    )


def _write_ledger(spec_dir: Path, records: list[dict]) -> None:
    qa = spec_dir / "qa"
    qa.mkdir(parents=True, exist_ok=True)
    (qa / "qa-run.ndjson").write_text(
        "\n".join(json.dumps(r) for r in records) + "\n",
        encoding="utf-8",
    )


def _touch(spec_dir: Path, rel: str, content: bytes = b"ok") -> str:
    path = spec_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return rel


def test_complete_proof_passes_for_all_surface_types(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    shot = _touch(tmp_path, "qa/screenshots/home.png")
    video = _touch(tmp_path, "qa/videos/run.webm")
    trace = _touch(tmp_path, "qa/traces/run.zip")
    http = _touch(tmp_path, "qa/traces/get.http.json")
    cmd = _touch(tmp_path, "qa/traces/add.command.txt")
    _write_ledger(tmp_path, [
        {"kind": "scenario_start", "scenario": "svc:Home", "target": "page"},
        {"kind": "screenshot", "scenario": "svc:Home", "path": shot},
        {"kind": "video", "scenario": "svc:Home", "path": video},
        {"kind": "playwright-trace", "scenario": "svc:Home", "path": trace},
        {"kind": "scenario_start", "scenario": "svc:GetNote", "target": "call"},
        {"kind": "http-trace", "scenario": "svc:GetNote", "path": http},
        {"kind": "scenario_start", "scenario": "svc:AddNote", "target": "command"},
        {"kind": "command-output", "scenario": "svc:AddNote", "path": cmd},
    ])
    assert check_qa_proof(tmp_path) == []


def test_missing_evidence_or_ledger_fails(tmp_path: Path) -> None:
    assert any("qa-evidence.json" in p for p in check_qa_proof(tmp_path))
    _write_evidence(tmp_path)
    assert any("qa-run.ndjson" in p for p in check_qa_proof(tmp_path))


def test_missing_required_proof_kinds_fail_per_surface(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    _write_ledger(tmp_path, [
        {"kind": "scenario_start", "scenario": "svc:Home", "target": "page"},
        {"kind": "scenario_start", "scenario": "svc:GetNote", "target": "call"},
        {"kind": "scenario_start", "scenario": "svc:AddNote", "target": "command"},
    ])
    problems = "\n".join(check_qa_proof(tmp_path))
    assert "screenshot" in problems
    assert "video" in problems
    assert "playwright-trace" in problems
    assert "http-trace" in problems
    assert "command-output" in problems


def test_empty_or_missing_artifact_file_fails(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    empty = _touch(tmp_path, "qa/traces/empty.http.json", b"")
    _write_ledger(tmp_path, [
        {"kind": "scenario_start", "scenario": "svc:GetNote", "target": "call"},
        {"kind": "http-trace", "scenario": "svc:GetNote", "path": empty},
        {"kind": "scenario_start", "scenario": "svc:AddNote", "target": "command"},
        {"kind": "command-output", "scenario": "svc:AddNote", "path": "qa/traces/gone.command.txt"},
    ])
    problems = "\n".join(check_qa_proof(tmp_path))
    assert "empty http-trace" in problems
    assert "missing command-output" in problems


def test_qa_play_routes_to_refix_when_layered_run_exits_0_without_proof(
    lane, book, stack, env, drive_flow
) -> None:
    from coder.qa.test_flow import _Agent, _flow, affected_report

    _Agent(lane, built="").build("services/api/service.py", "from ostler.words import about\n")
    report = affected_report(only=["AddTodo"], by_journey=[], direct_only=["AddTodo"], direct_journeys=[])
    book(plans={"services.api": report}, emit_proof=False)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "refix", result
    assert any("qa proof" in p for p in result.problems), result.problems


def test_mobile_and_desktop_targets_pass_with_screenshot_and_video_only(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    m_shot = _touch(tmp_path, "qa/screenshots/mobile-end.png")
    m_video = _touch(tmp_path, "qa/videos/mobile.mp4")
    d_shot = _touch(tmp_path, "qa/screenshots/desktop-end.png")
    d_video = _touch(tmp_path, "qa/videos/desktop.mp4")
    _write_ledger(tmp_path, [
        {"kind": "scenario_start", "scenario": "svc:MobileSignIn", "target": "mobile"},
        {"kind": "screenshot", "scenario": "svc:MobileSignIn", "path": m_shot},
        {"kind": "video", "scenario": "svc:MobileSignIn", "path": m_video},
        {"kind": "scenario_start", "scenario": "svc:DesktopOpen", "target": "desktop"},
        {"kind": "screenshot", "scenario": "svc:DesktopOpen", "path": d_shot},
        {"kind": "video", "scenario": "svc:DesktopOpen", "path": d_video},
    ])
    assert check_qa_proof(tmp_path) == []


def test_mobile_and_desktop_targets_fail_when_screenshot_or_video_missing(tmp_path: Path) -> None:
    _write_evidence(tmp_path)
    m_shot = _touch(tmp_path, "qa/screenshots/mobile-end.png")
    d_video = _touch(tmp_path, "qa/videos/desktop.mp4")
    _write_ledger(tmp_path, [
        {"kind": "scenario_start", "scenario": "svc:MobileSignIn", "target": "mobile"},
        {"kind": "screenshot", "scenario": "svc:MobileSignIn", "path": m_shot},
        {"kind": "scenario_start", "scenario": "svc:DesktopOpen", "target": "desktop"},
        {"kind": "video", "scenario": "svc:DesktopOpen", "path": d_video},
    ])
    problems = "\n".join(check_qa_proof(tmp_path))
    assert "svc:MobileSignIn (mobile): missing non-empty `video` proof" in problems
    assert "svc:DesktopOpen (desktop): missing non-empty `screenshot` proof" in problems
    assert "playwright-trace" not in problems
