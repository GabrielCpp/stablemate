"""The acceptance walk: which of a story's criteria the plan's `## Acceptance Walk` covers."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import markdown

from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.schemas.book_qa import StoryCriteria
from workhorse_workflows.kit import find_docs_root


CRITERIA_SECTIONS = ("Acceptance Criteria", "Non-Functional Acceptance Criteria")


def criteria_texts(story_text: str, sections: tuple[str, ...] = CRITERIA_SECTIONS) -> list[str]:
    """The top-level list items under each of the story's criteria sections, in order."""
    split = markdown.split(story_text)
    texts: list[str] = []
    for title in sections:
        section = split.find_section(title)
        if section is None:
            continue
        for part in section.walk():
            texts.extend(" ".join(bullet.text.split()) for bullet in part.bullets)
    return texts


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _story_file(story_path: str, repo_dir: str) -> Path:
    story = Path(story_path)
    if not story.is_absolute():
        story = find_docs_root(repo_dir) / story
    return story


@blueprint.node
def story_criteria(
    logger: logging.Logger,
    story_path: str = "",
    repo_dir: str = "",
) -> StoryCriteria:
    """The story's acceptance criteria, functional then non-functional, as the end review numbers them."""
    criteria = criteria_texts(_read(_story_file(story_path, repo_dir)))
    logger.info("the story lists %d acceptance criteria", len(criteria))
    return StoryCriteria(criteria=criteria)


__all__ = ["criteria_texts", "story_criteria"]
