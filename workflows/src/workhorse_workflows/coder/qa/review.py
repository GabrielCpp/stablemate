"""The checker's verdicts, read against the story's criteria."""
from __future__ import annotations

from workhorse_workflows.coder.qa.value import (
    BaseRed,
    BaseVerdict,
    FlagDifference,
    FlagVerdict,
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


def by_red(verdicts: list[BaseVerdict], count: int) -> dict[int, BaseVerdict]:
    """The first verdict given each red play numbered 1 to `count`. A number outside that range is dropped."""
    held: dict[int, BaseVerdict] = {}
    for verdict in verdicts:
        if 1 <= verdict.red <= count:
            held.setdefault(verdict.red, verdict)
    return held


def missing_reds(verdicts: list[BaseVerdict], count: int) -> list[int]:
    """The red play numbers with no verdict, in order."""
    held = by_red(verdicts, count)
    return [n for n in range(1, count + 1) if n not in held]


def missing_reds_text(missing: list[int]) -> str:
    """Return the report the review's next turn reads about the red plays it left out."""
    return (
        f"The review gave no verdict for red play {', '.join(map(str, missing))} of the books as they stood at story "
        "start. Give one verdict for each red play of the list."
    )


def by_flag(verdicts: list[FlagVerdict], count: int) -> dict[int, FlagVerdict]:
    """The first verdict given each flag difference numbered 1 to `count`. A number outside that range is dropped."""
    held: dict[int, FlagVerdict] = {}
    for verdict in verdicts:
        if 1 <= verdict.difference <= count:
            held.setdefault(verdict.difference, verdict)
    return held


def missing_flags(verdicts: list[FlagVerdict], count: int) -> list[int]:
    """The flag difference numbers with no verdict, in order."""
    held = by_flag(verdicts, count)
    return [n for n in range(1, count + 1) if n not in held]


def missing_flags_text(missing: list[int]) -> str:
    """Return the report the review's next turn reads about the flag differences it left out."""
    return (
        f"The review gave no verdict for flag difference {', '.join(map(str, missing))} the plays of the cells declared. "
        "Give one verdict for each flag difference of the list."
    )


def review_gaps(result: QaCheckResult, criteria: int, reds: int, flags: int = 0) -> str:
    """The report the review's next turn reads about the criteria, red plays and flag differences it left without a verdict, or empty when it judged them all."""
    missing = missing_criteria(result.verdicts, criteria)
    unjudged = missing_reds(result.base_verdicts, reds)
    unflagged = missing_flags(result.flag_verdicts, flags)
    return "\n\n".join(
        [
            *([missing_text(missing)] if missing else []),
            *([missing_reds_text(unjudged)] if unjudged else []),
            *([missing_flags_text(unflagged)] if unflagged else []),
        ]
    )


def flag_findings(verdicts: list[FlagVerdict], differences: list[FlagDifference]) -> list[QaFinding]:
    """One finding per flag difference judged `harm`, for the developer."""
    held = by_flag(verdicts, len(differences))
    return [
        QaFinding(
            id=f"review-flag-{n}",
            target=verdict.target or differences[n - 1].report,
            issue=f"A flag takes something from the person in `{differences[n - 1].service}`: {differences[n - 1].line}. {verdict.evidence}".strip(),
        )
        for n, verdict in sorted(held.items())
        if verdict.verdict == "harm"
    ]


def judged_findings(
    result: QaCheckResult, criteria: list[str], reds: list[BaseRed], flags: list[FlagDifference], story_path: str
) -> list[QaFinding]:
    """Every finding the checker's verdicts hold for the builder."""
    return [
        *unmet_findings(result.verdicts, criteria, story_path),
        *regression_findings(result.base_verdicts, reds),
        *flag_findings(result.flag_verdicts, flags),
    ]


def unshown_text(findings: list[QaFinding], defects: list[QaDefect]) -> str:
    """The question the operator reads about each failed verdict no failing test shows, or empty when each has its test."""
    prefix = {"criterion": "review-criterion", "red play": "review-base", "flag difference": "review-flag"}
    shown = {f"{prefix[defect.breaks]}-{defect.number}" for defect in defects if defect.breaks in prefix}
    left = [f"- {finding.issue}" for finding in findings if finding.id not in shown]
    if not left:
        return ""
    return "\n".join(
        ["The checker says these fail, and no failing test of its own shows it:", "", *left, "",
         "Say whether each one fails and how a test can show it, or that the story passes without it. Your answer goes to the checker."]
    )


def red_label(red: BaseRed) -> str:
    """The red play as a reader names it: the service, and the journey when there is one."""
    return f"`{red.service}` journey `{red.journey}`" if red.journey else f"`{red.service}` calls"


def regression_findings(verdicts: list[BaseVerdict], reds: list[BaseRed]) -> list[QaFinding]:
    """One finding per red play judged a `regression`, for the developer."""
    held = by_red(verdicts, len(reds))
    return [
        QaFinding(
            id=f"review-base-{n}",
            target=verdict.target or reds[n - 1].report,
            issue=f"The story broke what {red_label(reds[n - 1])} held before it: {verdict.evidence}".strip(),
        )
        for n, verdict in sorted(held.items())
        if verdict.verdict == "regression"
    ]


__all__ = [
    "by_criterion",
    "by_flag",
    "by_red",
    "flag_findings",
    "missing_flags",
    "missing_flags_text",
    "missing_criteria",
    "missing_reds",
    "missing_reds_text",
    "missing_text",
    "red_label",
    "regression_findings",
    "review_gaps",
    "unmet_findings",
    "unshown_text",
]
