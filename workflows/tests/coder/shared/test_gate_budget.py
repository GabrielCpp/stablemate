"""How long a gate ran, and the speed-up a clean gate past its budget files."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal

import pytest
from workhorse_workflows.coder.shared.schemas.dev import DispatchEntry, GateOutcome
from workhorse_workflows.coder.shared.service_gates import GATE_BUDGET_S, run_gate, slow_gate_follow_up

LOG = logging.getLogger("test")


def test_a_gate_reports_how_long_it_ran(tmp_path: Path) -> None:
    """The duration is what a budget is checked against."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "agents.yml").write_text("services:\n  go: {test: 'sleep 0.2'}\n", encoding="utf-8")
    outcome = run_gate(LOG, cwd=str(tmp_path), service="api", gate="test", service_type="go", repo_dir=str(tmp_path))
    assert outcome.status == "clean"
    assert outcome.seconds >= 0.2


def _entry() -> DispatchEntry:
    return DispatchEntry(service="acme::crates/app", repo="acme", cwd="/x")


def test_a_clean_gate_over_its_budget_files_a_speed_up() -> None:
    """A suite every lap reruns becomes owned work once it outgrows the budget."""
    outcome = GateOutcome(gate="test", status="clean", command="cargo test", seconds=GATE_BUDGET_S + 1200)
    filed = slow_gate_follow_up(outcome, _entry(), "filter-board")
    assert filed is not None
    assert filed.title == "make the test gate of crates/app finish under 10 min"
    assert filed.reason.startswith("`cargo test` took 30 min on filter-board.")
    assert (filed.repo, filed.area, filed.pattern) == ("acme", "gates", "speed-up-gate")


@pytest.mark.parametrize(
    ("status", "seconds"), [("clean", GATE_BUDGET_S), ("dirty", GATE_BUDGET_S * 3), ("skipped", 0.0)]
)
def test_a_gate_within_budget_or_not_clean_files_nothing(
    status: Literal["clean", "dirty", "skipped"], seconds: float
) -> None:
    """A failing gate goes back to the lap as a failure, and its time is no measure of the suite."""
    outcome = GateOutcome(gate="test", status=status, command="cargo test", seconds=seconds)
    assert slow_gate_follow_up(outcome, _entry(), "filter-board") is None
