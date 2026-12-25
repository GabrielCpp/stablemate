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
    """One finding per `unmet` criterion, for the developer."""
    held = by_criterion(verdicts, len(criteria))
    return [
        QaFinding(
            id=f"review-criterion-{n}",
            target=verdict.target or story_path,
            issue=f"Acceptance criterion {n} is unmet: {criteria[n - 1]}. {verdict.evidence}".strip(),
        )
        for n, verdict in sorted(held.items())
        if verdict.verdict == "unmet"
    ]


def review_gaps(result: QaCheckResult, criteria: int) -> str:
    """The report the review's next turn reads about the criteria it left without a verdict, or empty when it judged them all."""
    missing = missing_criteria(result.verdicts, criteria)
    return missing_text(missing) if missing else ""


def unshown_text(findings: list[QaFinding], defects: list[QaDefect]) -> str:
    """The question the operator reads about each failed verdict no failing test shows, or empty when each has its test."""
    shown = {f"review-criterion-{defect.number}" for defect in defects if defect.breaks == "criterion"}
    left = [f"- {finding.issue}" for finding in findings if finding.id not in shown]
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
