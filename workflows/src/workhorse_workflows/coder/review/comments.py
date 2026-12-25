"""The comments the checker raised on a story, round by round, in a file a person reads."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.check import red_test
from workhorse_workflows.coder.qa.value import BookPlay, CheckProof, CheckRecord, QaCheckResult, QaDefect, QaRemark, RecordProof

COMMENTS_FILE = "review.md"
HEAD = "# Review comments\n\nWhat the checker raised on this story, one part per round, and which comments were kept. The run writes this file and nothing reads it back.\n"
ROUND = "## Round "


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
def record_comments(logger: logging.Logger, spec_dir: str, result: QaCheckResult, proof: CheckProof, unshown: str = "") -> BookPlay:
    """Add a round to `review.md` in the spec dir: every comment the checker raised, and which of them were kept."""
    target = Path(spec_dir) / COMMENTS_FILE
    held = target.read_text(encoding="utf-8") if target.is_file() else HEAD
    number = 1 + held.count(f"\n{ROUND}")
    defects, remarks = (result.defects, result.remarks) if proof.refused else (proof.record.defects, proof.record.remarks)
    raised = [line for n, defect in enumerate(defects, 1) for line in _defect(n, defect)]
    noted = [line for n, remark in enumerate(remarks, 1) for line in _remark(n, remark)]
    kept = "none kept yet" if proof.refused else f"{len(defects)} kept"
    lines = [
        f"{len(defects) + len(remarks)} comment(s) raised, {kept}." if raised or noted else "The checker raised no comment.",
        *_part("Not settled, because the run refused the round" if proof.refused else "Kept: a failing test shows each one", raised),
        *_part("Not kept: no failing test shows them", noted),
        *_part("Why the run sent the round back to the checker", [proof.refused] if proof.refused else []),
        *_part("Asked of the operator", [unshown] if unshown else []),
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


__all__ = ["COMMENTS_FILE", "record_comments", "record_repair"]
