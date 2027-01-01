"""The per-criterion report a reviewer reads instead of the ledger."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.qa.report import (
    REPORT_FILE,
    ReportError,
    build_report,
    render_report,
    report_path,
    run_id_of,
    write_report,
)
from qa_report_helpers import (
    STEP_ONE,
    STEP_TWO,
    assert_record as _assert,
    scenario_start as _scenario_start,
    scenario_stop as _scenario_stop,
    spec_dir as _spec,
    stamped_log as _stamped_log,
    start as _start,
    step_record as _step,
    stop as _stop,
)




def test_a_criterion_is_pass_when_an_assertion_covering_it_passed(tmp_path: Path) -> None:
    spec = _spec(tmp_path, log=_stamped_log())
    data = build_report(spec)
    by_id = {row["id"]: row for row in data["criteria"]}
    assert by_id["ac:1"]["verdict"] == "PASS"
    assert by_id["ac:2"]["verdict"] == "PASS"
    assert data["status"] == "passed"
    assert data["runId"] == "qa-run-1"
    assert data["counts"] == {
        "assertions": 3, "passed": 3, "failed": 0, "sentinelsFailed": 0,
        "scenarios": 1, "scenariosPassed": 1, "scenariosFailed": 0, "aborted": 0,
    }


def test_a_criterion_is_fail_when_any_assertion_covering_it_failed(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        _assert("s", 1, "first look passes", "ac:1"),
        _assert("s", 2, "second look fails", "ac:1", result="FAIL", actual=500),
        _scenario_stop("s", "failed", assertions=2, failures=1),
        _stop("failed"),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["criteria"][0]["verdict"] == "FAIL"
    text = render_report(data)
    assert "### ac:1 — FAIL" in text
    assert "| `500` | `200` | ✗ FAIL |" in text


def test_an_aborted_scenario_proves_nothing_for_what_it_covered(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        _assert("s", 1, "the part before the crash", "ac:1"),
        _scenario_stop("s", "failed", aborted=True, message="Timeout 30000ms exceeded"),
        _stop("failed"),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["criteria"][0]["verdict"] == "UNPROVEN"
    assert "stopped early" in data["criteria"][0]["why"]
    assert any("`s` was aborted — Timeout 30000ms exceeded" in w for w in data["warnings"])
    assert "**aborted**" in render_report(data)


def test_a_sentinel_failure_does_not_fail_the_criterion(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        _assert("s", 1, "real check", "ac:1"),
        _assert("s", 2, "harness sentinel", "ac:1", result="FAIL", sentinel=True),
        _scenario_stop("s"),
        _stop(),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["criteria"][0]["verdict"] == "PASS"
    assert data["counts"]["assertions"] == 2
    assert data["counts"]["failed"] == 1
    assert data["counts"]["sentinelsFailed"] == 1
    assert "1 of the failures are harness sentinels" in render_report(data)
    assert "harness sentinel" in render_report(data)




def test_assertions_and_screenshots_sit_under_the_step_that_recorded_them(tmp_path: Path) -> None:
    spec = _spec(tmp_path, log=_stamped_log())
    data = build_report(spec)
    scenario = data["scenarios"][0]
    assert scenario["stamped"] is True
    assert [step["label"] for step in scenario["steps"]] == [STEP_ONE[1], STEP_TWO[1]]
    assert [view["id"] for view in scenario["steps"][0]["asserts"]] == ["s-1"]
    assert [view["path"] for view in scenario["steps"][0]["artifacts"]] == ["qa/screenshots/after-sign-in.png"]
    assert [view["id"] for view in scenario["steps"][1]["asserts"]] == ["s-2"]
    assert [view["id"] for view in scenario["outside"]["asserts"]] == ["s-3"]

    text = render_report(data)
    ac1 = text.split("### ac:1 — PASS", 1)[1].split("### ac:2", 1)[0]
    assert "_Step: sign in with the provisioned account_" in ac1
    assert "the tree has a root" not in ac1
    assert "![after-sign-in.png](qa/screenshots/after-sign-in.png)" in ac1
    assert "[s-1.json](qa/asserts/s-1.json)" in ac1
    steps = text.split("## Scenarios, step by step", 1)[1]
    assert steps.index("1. **sign in with the provisioned account** — ok") < steps.index("2. **fetch the page tree** — ok")
    assert "- _Outside any step_" in steps
    assert "✓ tidy-up succeeded — actual `ok` (covers nothing)" in steps


def test_a_captured_value_is_a_row_under_the_step_it_ran_in(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        {"kind": "capture", "scenario": "s", "key": "tenant", "value": "acme"},
        _assert("s", 1, "sign-in responds 200", "ac:1", step=STEP_ONE),
        {"kind": "capture", "scenario": "s", "key": "session_id", "value": "sess-7f3", "step": STEP_ONE[0], "step_label": STEP_ONE[1]},
        _step("s", *STEP_ONE),
        _scenario_stop("s", assertions=1, failures=0),
        _stop(),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    scenario = data["scenarios"][0]
    assert [(view["key"], view["value"]) for view in scenario["steps"][0]["captures"]] == [("session_id", "sess-7f3")]
    assert [(view["key"], view["value"]) for view in scenario["outside"]["captures"]] == [("tenant", "acme")]
    assert not any("capture" in warning for warning in data["warnings"])

    steps = render_report(data).split("## Scenarios, step by step", 1)[1].split("## Warnings", 1)[0]
    step_one = steps.split("1. **sign in with the provisioned account**", 1)[1].split("- _Outside any step_", 1)[0]
    assert "- captured `session_id` = `sess-7f3`" in step_one
    assert "- captured `tenant` = `acme`" in steps.split("- _Outside any step_", 1)[1]


def test_a_step_the_ledger_never_closed_is_marked_unfinished(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        _assert("s", 1, "first look", "ac:1", step=STEP_ONE),
        _step("s", *STEP_ONE, exit_code=1, unfinished=True),
        _scenario_stop("s", "failed", aborted=True),
        _stop("failed"),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["scenarios"][0]["steps"][0]["unfinished"] is True
    text = render_report(data)
    assert "— **did not finish**" in text
    assert "— did not finish" in text.split("## Scenarios, step by step", 1)[1]


def test_a_step_stamped_but_never_recorded_is_also_unfinished(tmp_path: Path) -> None:
    log = [_start(), _scenario_start("s", "ac:1"), _assert("s", 1, "first look", "ac:1", step=STEP_ONE), _scenario_stop("s", "failed", aborted=True), _stop("failed")]
    spec = _spec(tmp_path, log=log)
    step = build_report(spec)["scenarios"][0]["steps"][0]
    assert step["label"] == STEP_ONE[1]
    assert step["unfinished"] is True


def test_a_ledger_without_stamps_lists_assertions_per_scenario_and_says_so(tmp_path: Path) -> None:
    """Order cannot tell an assertion inside a step from one between two steps, so the report does not guess — and tells the reader why there is no step-by-step account."""
    log = [
        _start(),
        _scenario_start("s", "ac:1"),
        _assert("s", 1, "first look", "ac:1"),
        _step("s", *STEP_ONE),
        _assert("s", 2, "second look", "ac:1"),
        _scenario_stop("s"),
        _stop(),
    ]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    scenario = data["scenarios"][0]
    assert scenario["stamped"] is False
    assert scenario["steps"][0]["asserts"] == []
    assert [view["id"] for view in scenario["outside"]["asserts"]] == ["s-1", "s-2"]
    assert any("predates step stamps" in warning for warning in data["warnings"])
    assert "this ledger does not say which step each ran in" in render_report(data)




def test_the_warnings_name_what_a_reviewer_should_distrust(tmp_path: Path) -> None:
    log = [
        _start(),
        _scenario_start("s", "ac:1", "ac:77"),
        _assert("s", 1, "covers nothing"),
        _assert("s", 2, "no actual", "ac:1", actual=None),
        {"kind": "runner_error", "status": "invalid", "message": "driver cleanup failed", "problems": ["web: boom"]},
        _scenario_stop("s"),
        _stop(),
    ]
    spec = _spec(tmp_path, log=log)
    warnings = "\n".join(build_report(spec)["warnings"])
    assert "1 assertion(s) declare no `covers`" in warnings and "`s-1`" in warnings
    assert "recorded no `actual` value" in warnings and "`s-2`" in warnings
    assert "runner error: driver cleanup failed: web: boom" in warnings


def test_a_clean_run_has_no_warnings(tmp_path: Path) -> None:
    log = [_start(), _scenario_start("s", "ac:1"), _assert("s", 1, "looked", "ac:1", step=STEP_ONE), _step("s", *STEP_ONE), _scenario_stop("s"), _stop()]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["warnings"] == []
    assert "_None — every criterion" in render_report(data)


def test_a_run_that_never_closed_is_reported_incomplete(tmp_path: Path) -> None:
    log = [_start(), _scenario_start("s", "ac:1"), _assert("s", 1, "looked", "ac:1")]
    spec = _spec(tmp_path, log=log)
    data = build_report(spec)
    assert data["status"] == "incomplete"
    assert any("no session_stop" in w for w in data["warnings"])
    assert any("`s` never stopped" in w for w in data["warnings"])
    assert "**INCOMPLETE**" in render_report(data)


def test_a_missing_ledger_is_a_refusal(tmp_path: Path) -> None:
    spec = tmp_path / "docs/specs/story-1"
    spec.mkdir(parents=True)
    with pytest.raises(ReportError):
        build_report(spec)




def test_the_scored_report_is_a_typed_spec_doc_carrying_its_run_id(tmp_path: Path) -> None:
    spec = _spec(tmp_path, log=_stamped_log())
    path = write_report(spec)
    assert path == spec / REPORT_FILE == report_path(spec)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\ntype: spec.qa-report\n---\n")
    assert "<!-- run: qa-run-1 status: passed -->" in text
    assert run_id_of(path) == "qa-run-1"
    assert run_id_of(spec / "qa-context.json") is None
    assert run_id_of(spec / "nope.md") is None


def test_a_dry_run_s_report_sits_beside_its_own_ledger_untyped(tmp_path: Path) -> None:
    spec = _spec(tmp_path, log=_stamped_log(), qa_dirname="qa/try-1")
    path = write_report(spec, label="try-1")
    assert path == spec / "qa/try-1/report.md"
    text = path.read_text(encoding="utf-8")
    assert not text.startswith("---")
    assert "(dry run `try-1`)" in text
    assert "`qa/try-1/qa-run.ndjson`" in text
    assert not (spec / REPORT_FILE).exists()
    assert write_report(spec, qa_dirname="qa/try-1") == path
    with pytest.raises(ValueError):
        write_report(spec, label="try-2", qa_dirname="qa/try-1")


def test_rendering_is_deterministic(tmp_path: Path) -> None:
    spec = _spec(tmp_path, log=_stamped_log())
    assert write_report(spec).read_text() == write_report(spec).read_text()
