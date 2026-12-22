"""What the dev owner's next turn reads: its plan, a gate's failure, the cases found so far."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from workhorse_workflows.coder.dev.value import FailureReport, PlanFields


def plan_arg(result: PlanFields) -> dict[str, Any]:
    """The structural half of the dev owner's reply, as `record_plan` takes it."""
    return result.model_dump(
        include={
            "services",
            "implementation_order",
            "shared_packages",
            "verification_setup",
            "fixtures",
        }
    )


def report_text(report: FailureReport) -> str:
    """A gate's failure as the markdown the dev owner's next turn reads."""
    lines = [f"Gate: {report.source}"]
    if report.command:
        lines.append(f"Command: `{report.command}`")
    if report.cwd:
        lines.append(f"Directory: `{report.cwd}`")
    lines += [
        f"- `{f.target or '(no target)'}`: {f.issue}" + (f" Repair: {f.repair}" if f.repair else "")
        for f in report.findings
    ]
    if report.output.strip():
        lines += ["", "```", report.output.strip(), "```"]
    return "\n".join(lines)


def cases_text(cases: Sequence[str]) -> str:
    """The cases a build turn is handed, one line each."""
    return "\n".join(f"- {case}" for case in cases)


__all__ = ["cases_text", "plan_arg", "report_text"]
