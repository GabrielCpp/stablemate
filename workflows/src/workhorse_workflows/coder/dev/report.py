"""What the dev owner's next turn reads: its plan, a gate's failure, its open findings, the rejected answers."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from workhorse_workflows.coder.shared.schemas.dev import FailureReport, PlanFields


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


def findings_text(problems: Sequence[str]) -> str:
    """The defects a repair turn answers, one line each."""
    return "\n".join(f"- {problem}" for problem in problems)


def rejected_text(rejected: dict[str, str], errors: Sequence[str]) -> str:
    """Why the last sign-off pass kept answers open, as the dev owner's next turn reads it."""
    lines = [f"- `{fid}`: {why}" for fid, why in rejected.items()]
    lines += [f"- {err}" for err in errors]
    return "\n".join(lines)


__all__ = ["findings_text", "plan_arg", "rejected_text", "report_text"]
