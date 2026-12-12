"""The scenarios the last scored QA run did not pass, read off its run log."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any


from workhorse_workflows.kit.qa import support as qa_support
from workhorse_workflows.kit.qa.schemas import QaPlanRun


def failed_scenario_ids(result: QaPlanRun) -> tuple[str, ...]:
    """The scenarios a failed run did not pass, sorted; empty for every other status."""
    if result.status != "failed":
        return ()
    scenarios = result.ostler.get("scenarios")
    if not isinstance(scenarios, dict):
        return ()
    return tuple(
        sorted(
            str(name)
            for name, outcome in scenarios.items()
            if isinstance(outcome, dict) and outcome.get("status") != "passed"
        )
    )


def failed_scenarios_arg(
    spec_dir: str, ids: Sequence[str], label: str | None = None
) -> list[dict[str, Any]]:
    """Each failed scenario with the assertions it failed, as the owner prompt lists them."""
    if not spec_dir or not ids:
        return []
    log = (
        qa_support.scored_run_log(Path(spec_dir))
        if label is None
        else qa_support.labelled_run_log(Path(spec_dir), label)
    )
    failed = qa_support.failed_assertions(log)
    return [{"id": sid, "failed_assertions": failed.get(sid, [])} for sid in ids]


__all__ = ["failed_scenario_ids", "failed_scenarios_arg"]
