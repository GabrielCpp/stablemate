"""What the dev owner's next turn reads: its plan, a gate's failure, its open findings, the earlier repairs beside them, the rejected answers."""
from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from ostler.answers import parse_answers

from workhorse_workflows.coder.dev.value import FailureReport, PlanFields
from workhorse_workflows.coder.review.value import StoryReview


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


def _same_file(one: str, other: str) -> bool:
    """Whether two paths name one file, when either may open with its repository's name."""
    return one == other or one.endswith(f"/{other}") or other.endswith(f"/{one}")


def repeats_text(problems: Sequence[str], answers: str) -> str:
    """Each file a handed defect targets that an earlier answer already repaired, with the defects and commits of those repairs."""
    targets = [re.sub(r":\d.*$", "", found.group(1)) for p in problems if (found := re.match(r"\S+: (\S+): ", p))]
    repairs: dict[str, list[str]] = {}
    for answer in parse_answers(answers).answers:
        if answer.disposition != "fixed":
            continue
        commits = ", ".join(f"`{sha}`" for sha in answer.commits)
        for path in dict.fromkeys(answer.paths):
            if any(_same_file(path, target) for target in targets):
                repairs.setdefault(path, []).append(f"`{answer.finding_id}`" + (f" in {commits}" if commits else ""))
    return "\n".join(f"- `{path}`: {'; '.join(made)}" for path, made in repairs.items())


def earlier_text(problems: Sequence[str], review: StoryReview | None) -> str:
    """Every defect an earlier review of the story confirmed that is not handed over now, one line each."""
    if review is None:
        return ""
    handed = {problem.split(": ", 1)[0] for problem in problems}
    found = {d.id: d.payload.get("summary") or "" for report in [*review.earlier, review.report] for d in report.defects}
    return "\n".join(f"- `{fid}`: {summary}" for fid, summary in found.items() if fid not in handed)


def rejected_text(rejected: dict[str, str], errors: Sequence[str]) -> str:
    """Why the last sign-off pass kept answers open, as the dev owner's next turn reads it."""
    lines = [f"- `{fid}`: {why}" for fid, why in rejected.items()]
    lines += [f"- {err}" for err in errors]
    return "\n".join(lines)


__all__ = ["earlier_text", "findings_text", "plan_arg", "rejected_text", "repeats_text", "report_text"]
