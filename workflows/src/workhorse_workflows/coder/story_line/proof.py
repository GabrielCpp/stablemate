"""The text a run's pull requests open on: who read each story's change and what QA showed of it."""
from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

from ostler import Ostler

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.base import criterion_rows
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.work_item.story import resolve_story
from workhorse_workflows.kit import find_docs_root

_UNPROVEN = ("unobserved", "none")


def _read(reviews: list[ReviewOutcome | None]) -> str:
    """The first line: who read the change, what they found and what came after them, with the stories no review read."""
    held = [review for review in reviews if review is not None]
    unread = len(reviews) - len(held)
    parts = []
    if held:
        parts.append(
            f"Fresh agent sessions that did not write this change read {len(held)} story(ies) once each. "
            f"They found {sum(len(r.cases) for r in held)} missing case(s) and filed "
            f"{sum(len(r.remarks) for r in held)} remark(s) as debt."
        )
    if any(review.cases for review in held):
        parts.append("The code written for those cases was played by QA and not read again.")
    if unread:
        parts.append(f"No recorded review read {unread} of its {len(reviews)} story(ies).")
    return " ".join(parts)


def _shown(story: str, rows: list[tuple[str, str]]) -> list[str]:
    """What QA showed of one story, then each criterion nothing proved."""
    if not rows:
        return [f"- **{story}**: QA left no verdict."]
    counts = Counter(verdict for _, verdict in rows)
    said = ", ".join(f"{count} {verdict}" for verdict, count in counts.items() if verdict not in _UNPROVEN)
    head = f"- **{story}**: {len(rows)} acceptance criteria. {said or 'none proven'}."
    return [head, *(f"  - Not proven: {text}" for text, verdict in rows if verdict in _UNPROVEN)]


def _stub_proof(*_args: object, **_kwargs: object) -> str:
    """`run_proof` under `--dry-run`: no story was read, so there is nothing to say."""
    return ""


@blueprint.node(stub=_stub_proof)
def run_proof(logger: logging.Logger, stories: list[str], repo_dir: str = "") -> str:
    """The proof of every story the run closed, or nothing when it closed none."""
    if not stories:
        return ""
    planning = Ostler(find_docs_root(repo_dir))
    folders = [Path(planning.spec_path(resolve_story(planning, story)[1].eid)) for story in stories]
    reviews = [stored_review(str(folder)) for folder in folders]
    lines = [_read(reviews), "", "What QA showed of each story:", ""]
    for story, folder in zip(stories, folders, strict=True):
        lines += _shown(story, criterion_rows(folder))
    logger.info("wrote the proof of %d story(ies)", len(stories))
    return "\n".join(lines)


__all__ = ["run_proof"]
