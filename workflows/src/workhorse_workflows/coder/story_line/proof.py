"""The text a run's pull requests open on: who checked each story and what QA showed of it."""
from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

from ostler import Ostler

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.base import criterion_rows
from workhorse_workflows.coder.qa.check import stored_check
from workhorse_workflows.coder.qa.value import CheckRecord
from workhorse_workflows.coder.work_item.story import resolve_story
from workhorse_workflows.coder.review.comments import COMMENTS_FILE
from workhorse_workflows.kit import find_docs_root
from workhorse_workflows.kit.paths import artifacts_root

_UNPROVEN = ("unobserved", "none")


def _read(checks: list[CheckRecord | None]) -> str:
    """The first line: who checked the stories and what they found, with the stories nobody checked."""
    held = [check for check in checks if check is not None and check.closed]
    unread = len(checks) - len(held)
    parts = []
    if held:
        parts.append(
            f"A fresh agent session that did not write the change checked each of {len(held)} story(ies). "
            f"They left {sum(len(c.defects) for c in held)} failing test(s) that the builder then made pass, and filed "
            f"{sum(len(c.remarks) for c in held)} remark(s) as debt. Each repair is proven by those tests, and nobody read it again."
        )
    if unread:
        parts.append(f"No recorded check covers {unread} of its {len(checks)} story(ies).")
    return " ".join(parts)


def _shown(story: str, rows: list[tuple[str, str]]) -> list[str]:
    """What QA showed of one story, then each criterion nothing proved."""
    if not rows:
        return [f"- **{story}**: QA left no verdict."]
    counts = Counter(verdict for _, verdict in rows)
    said = ", ".join(f"{count} {verdict}" for verdict, count in counts.items() if verdict not in _UNPROVEN)
    head = f"- **{story}**: {len(rows)} acceptance criteria. {said or 'none proven'}."
    return [head, *(f"  - Not proven: {text}" for text, verdict in rows if verdict in _UNPROVEN)]


def _from_artifacts(path: Path) -> str:
    """The path as the artifacts folder holds it, and only its last folders when it lies elsewhere."""
    root = artifacts_root().resolve()
    full = path.resolve()
    return str(full.relative_to(root)) if full.is_relative_to(root) else "/".join(full.parts[-3:])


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
    checks = [stored_check(folder) for folder in folders]
    comments = [folder / COMMENTS_FILE for folder in folders if (folder / COMMENTS_FILE).is_file()]
    lines = [_read(checks), ""]
    if comments:
        lines += ["Every comment of the review, kept or not, is in these files of the artifacts folder:", ""]
        lines += [f"- `{_from_artifacts(path)}`" for path in comments] + [""]
    lines += ["What QA showed of each story:", ""]
    for story, folder in zip(stories, folders, strict=True):
        lines += _shown(story, criterion_rows(folder))
    logger.info("wrote the proof of %d story(ies)", len(stories))
    return "\n".join(lines)


__all__ = ["run_proof"]
