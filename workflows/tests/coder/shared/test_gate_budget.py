"""How long a gate ran."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder.shared.service_gates import run_gate

LOG = logging.getLogger("test")


def test_a_gate_reports_how_long_it_ran(tmp_path: Path) -> None:
    """The duration is what a budget is checked against."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "agents.yml").write_text("services:\n  go: {test: 'sleep 0.2'}\n", encoding="utf-8")
    outcome = run_gate(LOG, cwd=str(tmp_path), service="api", gate="test", service_type="go", repo_dir=str(tmp_path))
    assert outcome.status == "clean"
    assert outcome.seconds >= 0.2
