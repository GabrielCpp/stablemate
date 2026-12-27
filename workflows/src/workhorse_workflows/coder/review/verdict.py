"""The checker's verdicts, read against the story's criteria."""
from __future__ import annotations

from workhorse_workflows.coder.qa.value import (
    QaDefect,
    QaFinding,
    QaCheckResult,
    ReviewVerdict,
)

def by_criterion(verdicts: list[ReviewVerdict], count: int) -> dict[int, ReviewVerdict]:
    """The first verdict given each criterion numbered 1 to `count`. A number outside that range is dropped."""
    held: dict[int, ReviewVerdict] = {}
    for verdict in verdicts:
        if 1 <= verdict.criterion <= count:
            held.setdefault(verdict.criterion, verdict)
    return held


def missing_criteria(verdicts: list[ReviewVerdict], count: int) -> list[int]:
    """The criterion numbers with no verdict, in order."""
    held = by_criterion(verdicts, count)
    return [n for n in range(1, count + 1) if n not in held]


def missing_text(missing: list[int]) -> str:
    """Return the report the review's next turn reads."""
    return (
        f"The review gave no verdict for criterion {', '.join(map(str, missing))}. "
        "Give one verdict for each criterion of the list."
    )


def unmet_findings(verdicts: list[ReviewVerdict], criteria: list[str], story_path: str) -> list[QaFinding]:
    """One finding per `unmet` verdict, for the developer."""
    count = len(criteria)
    seen: dict[int, int] = {}
    found: list[QaFinding] = []
    for verdict in sorted(
        (v for v in verdicts if 1 <= v.criterion <= count and v.verdict == "unmet"),
        key=lambda v: v.criterion,
    ):
        n = verdict.criterion
        seen[n] = seen.get(n, 0) + 1
        finding_id = f"review-criterion-{n}" if seen[n] == 1 else f"review-criterion-{n}-{seen[n]}"
        found.append(
            QaFinding(
                id=finding_id,
                target=verdict.target or story_path,
                issue=f"Acceptance criterion {n} is unmet: {criteria[n - 1]}. {verdict.evidence}".strip(),
            )
        )
    return found


def review_gaps(result: QaCheckResult, criteria: int) -> str:
    """The report the review's next turn reads about the criteria it left without a verdict, or empty when it judged them all."""
    missing = missing_criteria(result.verdicts, criteria)
    return missing_text(missing) if missing else ""


def unshown_text(findings: list[QaFinding], defects: list[QaDefect]) -> str:
    """The question the operator reads about each failed verdict no failing test shows, or empty when each has its test."""
    remaining: dict[int, int] = {}
    for defect in defects:
        if defect.breaks == "criterion":
            remaining[defect.number] = remaining.get(defect.number, 0) + 1
    left: list[str] = []
    for finding in findings:
        parts = finding.id.removeprefix("review-criterion-").split("-")
        if parts and parts[0].isdigit():
            number = int(parts[0])
            if remaining.get(number, 0) > 0:
                remaining[number] -= 1
                continue
        left.append(f"- {finding.issue}")
    if not left:
        return ""
    return "\n".join(
        ["The checker says these fail, and no failing test of its own shows it:", "", *left]
    )


__all__ = [
    "by_criterion",
    "missing_criteria",
    "missing_text",
    "review_gaps",
    "unmet_findings",
    "unshown_text",
]
