"""The comments the checker raised on a story, round by round, in a file a person reads."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.check import red_test
from workhorse_workflows.coder.review.value import Comments, RepoRange
from workhorse_workflows.coder.qa.value import BookPlay, CheckProof, CheckRecord, QaCheckResult, QaDefect, QaRemark, RecordProof

COMMENTS_FILE = "review.md"
HEAD = "# Review comments\n\nWhat the checker raised on this change, one part per round, and which comments were kept. The run writes this file.\n"
ROUND = "## Round "
STARTED = "Review `{run}` started "
ENDED = "Review `{run}` ended: "


def _line(text: str) -> str:
    return " ".join(text.split())


def _broken(defect: QaDefect) -> str:
    return _line(defect.rule) if defect.rule else f"{defect.breaks} {defect.number}"


def _defect(number: int, defect: QaDefect) -> list[str]:
    return [
        f"{number}. **{_line(defect.issue)}**",
        f"   - Where: `{defect.target}`",
        f"   - Breaks: {_broken(defect)}",
        f"   - Test: `{defect.test}`",
        f"   - It printed: `{_line(defect.failure)}`",
    ]


def _remark(number: int, remark: QaRemark) -> list[str]:
    return [
        f"{number}. **{_line(remark.issue)}**",
        f"   - Where: `{remark.target}`",
        f"   - Kind: {remark.category}",
        f"   - Why: {_line(remark.cause)}",
    ]


def _criteria(result: QaCheckResult, criteria: list[str]) -> list[str]:
    """Each criterion the checker saw fail or could not observe, with what it saw."""
    return [
        f"- {verdict.criterion}. {_line(criteria[verdict.criterion - 1])} It is {verdict.verdict}: {_line(verdict.evidence)}"
        for verdict in result.verdicts
        if verdict.verdict in ("unmet", "unobserved") and 0 < verdict.criterion <= len(criteria)
    ]


def _conflicts(result: QaCheckResult) -> list[str]:
    return [f"- {_line(pair.higher)} Against: {_line(pair.lower)} The app today: {_line(pair.app)}" for pair in result.conflicts]


def _part(title: str, lines: list[str]) -> list[str]:
    return ["", f"### {title}", "", *lines] if lines else []


def _block(lines: list[str]) -> str:
    return "\n" + "\n".join(lines).strip("\n") + "\n"


def _append(spec_dir: str, lines: list[str]) -> str:
    """Add the lines at the end of the file, and nothing when it already ends with them."""
    target = Path(spec_dir) / COMMENTS_FILE
    held = target.read_text(encoding="utf-8") if target.is_file() else HEAD
    added = _block(lines)
    if not held.endswith(added):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(held + added, encoding="utf-8")
    return str(target)


@blueprint.node
def open_comments(logger: logging.Logger, spec_dir: str, run: str, starter: str) -> Comments:
    """Write in `review.md` when the review started and who started it, once per review."""
    target = Path(spec_dir) / COMMENTS_FILE
    held = target.read_text(encoding="utf-8") if target.is_file() else ""
    started = STARTED.format(run=run)
    _, found, since = held.rpartition(started)
    if found and ENDED.format(run=run) not in since:
        return Comments(path=str(target))
    opened = f"{started}{datetime.now().astimezone():%Y-%m-%d %H:%M %z} by {starter}."
    logger.info("the comments of this review are kept in %s", target)
    return Comments(path=_append(spec_dir, [opened]))


@blueprint.node
def close_comments(logger: logging.Logger, spec_dir: str, run: str, outcome: str) -> BookPlay:
    """Write in `review.md` how the review ended."""
    logger.info("the review ended: %s", outcome)
    return BookPlay(exit_code=0, output=_append(spec_dir, [ENDED.format(run=run) + _line(outcome)]))


@blueprint.node
def record_comments(
    logger: logging.Logger,
    spec_dir: str,
    result: QaCheckResult,
    proof: CheckProof,
    unshown: str = "",
    repos: list[RepoRange] | None = None,
    criteria: list[str] | None = None,
    asides: list[str] | None = None,
) -> BookPlay:
    """Add a round to `review.md` in the spec dir: every comment the checker raised, and which of them were kept."""
    target = Path(spec_dir) / COMMENTS_FILE
    held = target.read_text(encoding="utf-8") if target.is_file() else HEAD
    number = 1 + held.count(f"\n{ROUND}")
    defects, remarks = (result.defects, result.remarks) if proof.refused else (proof.record.defects, proof.record.remarks)
    raised = [line for n, defect in enumerate(defects, 1) for line in _defect(n, defect)]
    noted = [line for n, remark in enumerate(remarks, 1) for line in _remark(n, remark)]
    kept = "none kept yet" if proof.refused else f"{len(defects)} kept"
    judged = [f"- `{Path(repo.path).name}`: `{repo.base[:12]}` to `{repo.head[:12]}`{', with files no commit holds' if repo.dirty else ''}" for repo in repos or []]
    lines = [
        f"{len(defects) + len(remarks)} comment(s) raised, {kept}." if raised or noted else "The checker raised no comment.",
        *_part("Not settled, because the run refused the round" if proof.refused else "Kept: a failing test shows each one", raised),
        *_part("Not kept: no failing test shows them", noted),
        *_part("Why the run sent the round back to the checker", [proof.refused] if proof.refused else []),
        *_part("Fails with no test that shows it", [unshown] if unshown else []),
        *_part("Criteria not met or not observed", _criteria(result, criteria or [])),
        *_part("Rules that contradict each other", _conflicts(result)),
        *_part("What was read", [*judged, *(f"- {aside}" for aside in asides or [])]),
    ]
    if number > 1 and held.endswith(_block([f"{ROUND}{number - 1}", "", *lines])):
        return BookPlay(exit_code=0, output=str(target))
    logger.info("round %d of the check: %d defect(s), %d remark(s)", number, len(defects), len(remarks))
    return BookPlay(exit_code=0, output=_append(spec_dir, [f"{ROUND}{number}", "", *lines]))


@blueprint.node
def record_repair(logger: logging.Logger, spec_dir: str, record: CheckRecord, held: RecordProof) -> BookPlay:
    """Add to `review.md` in the spec dir what the builder's repair did to each defect the checker showed."""
    outcomes = [
        f"- {'Still red' if red_test(defect, held) else 'Repaired'}: {_line(defect.issue)} (`{defect.test}`)" for defect in record.defects
    ]
    changed = [f"- A test of the checker no longer reads as written: `{path}`" for path in held.changed]
    if not (outcomes or changed):
        return BookPlay(exit_code=0, output="")
    logger.info("recording the repair of %d defect(s)", len(outcomes))
    return BookPlay(exit_code=0, output=_append(spec_dir, _part("After a repair", [*outcomes, *changed])))


__all__ = ["COMMENTS_FILE", "close_comments", "open_comments", "record_comments", "record_repair"]
