"""The shape a written story must hold, checked with no agent."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler.frontmatter_values import frontmatter_services
from ostler import deliveries, markdown, milestone_target, registry
from ostler.milestones import MilestoneSelectionError
from ostler.model import read_doc, required_section_problems
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.request.request import pick_milestone
from workhorse_workflows.author.story_split.design import design_rows
from workhorse_workflows.author.story_split.value import Story
from workhorse_workflows.kit.paths import find_repo_root, ostler_for

MIN_CRITERIA = 1
MAX_CRITERIA = 7
MAX_WORDS = 350
NOTES = "Technical Notes"
CRITERIA = "Acceptance Criteria"
_TARGET_PREFIXES = (
    f"{milestone_target.TARGET_DIR}/{milestone_target.MANUALS_SUBDIR}/",
    f"{milestone_target.TARGET_DIR}/{milestone_target.FEATURES_SUBDIR}/",
    f"{milestone_target.TARGET_DIR}/{milestone_target.MOCKUPS_SUBDIR}/",
    f"{milestone_target.TARGET_DIR}/{milestone_target.SYSTEMS_SUBDIR}/",
)


def _placed(milestone: str, repo_dir: str) -> set[str]:
    return {path for page in design_rows(milestone, repo_dir, amend=True) for path in page.paths}


def _milestone_folder(milestone: str, repo_dir: str) -> Path | None:
    okf = ostler_for(repo_dir)
    if milestone:
        found = okf.graph.milestone_by_name(milestone)
        return found.path.parent if found is not None else None
    try:
        return pick_milestone(okf, "", amend=True).path.parent
    except MilestoneSelectionError:
        return None


def _is_target_file(folder: Path | None, named: str) -> bool:
    if folder is None or not named.startswith(_TARGET_PREFIXES):
        return False
    target_root = (folder / milestone_target.TARGET_DIR).resolve()
    candidate = (folder / named).resolve()
    return candidate.is_relative_to(target_root) and candidate.is_file()


def _title_faults(doc: markdown.MarkdownDoc) -> list[str]:
    first = next((raw.strip() for raw in doc.body.splitlines() if raw.strip()), "")
    if first.startswith("# ") and first[2:].strip():
        return []
    return ["the story has no `# <title>` line"]


def _section_faults(doc: markdown.MarkdownDoc) -> list[str]:
    return [f"required section `## {spec.heading}` is {problem}" for spec, problem in required_section_problems(doc, registry.STORY_SECTIONS)]


def _service_faults(doc: markdown.MarkdownDoc, repo_dir: str) -> list[str]:
    planning = ostler_for(repo_dir)
    frontmatter = doc.frontmatter or {}
    if unsaid := planning.services_unsaid(frontmatter):
        return [unsaid]
    books = planning.service_books()
    return [
        f"`services:` names `{name}`, and the books are {', '.join(sorted(books))}"
        for name in frontmatter_services(frontmatter) if books and name.rsplit("/", 1)[-1] not in books
    ]


def _delivery_faults(doc: markdown.MarkdownDoc, repo_dir: str) -> list[str]:
    return deliveries.faults(doc.frontmatter or {}, find_repo_root(repo_dir))


def _criteria_faults(doc: markdown.MarkdownDoc) -> list[str]:
    section = doc.find_section(CRITERIA)
    if section is None or section.is_empty:
        return []
    count = sum(len(part.bullets) for part in section.walk())
    if MIN_CRITERIA <= count <= MAX_CRITERIA:
        return []
    return [f"`## {CRITERIA}` holds {count} lines, and a story holds {MIN_CRITERIA} to {MAX_CRITERIA}: cut a story that needs more in two"]


def _size_faults(doc: markdown.MarkdownDoc) -> list[str]:
    notes = doc.find_section(NOTES)
    lines = doc.body.splitlines()
    above = lines[: notes.line_start] if notes is not None else lines
    words = len(" ".join(above).split())
    if words <= MAX_WORDS:
        return []
    return [f"the story holds {words} words above its technical notes, and the limit is {MAX_WORDS}: cut it in two"]


def _notes_faults(doc: markdown.MarkdownDoc, milestone: str, repo_dir: str) -> list[str]:
    section = doc.find_section(NOTES)
    if section is None or section.is_empty:
        return []
    faults = [
        f"technical notes are list lines, and this line is not one: {raw.strip()[:60]}"
        for raw in section.body.splitlines()
        if raw.strip() and not raw.lstrip().startswith(("- ", "* "))
    ]
    root = find_repo_root(repo_dir)
    placed = _placed(milestone, repo_dir)
    folder = _milestone_folder(milestone, repo_dir)
    for bullet in section.bullets:
        spans = markdown.all_code_spans(bullet.text)
        named = spans[0].split("::")[0].strip().removeprefix("./") if spans else ""
        if not named:
            faults.append(f"a technical note names no file: {bullet.text.strip()[:60]}")
        elif named not in placed and not (root / named).is_file() and not _is_target_file(folder, named):
            faults.append(
                f"technical note `{named}` names no file that exists, none in the milestone's target folder, "
                "and none a linked design page places"
            )
    return faults


@blueprint.node
def check_story(logger: logging.Logger, story: Story, milestone: str = "", repo_dir: str = "") -> list[str]:
    """List the faults of one written story against the story shape, one line each."""
    path = Path(story.path)
    if not path.is_file():
        return [f"the story file is missing at {path}"]
    doc = read_doc(path)
    faults = [
        *_title_faults(doc),
        *_section_faults(doc),
        *_service_faults(doc, repo_dir),
        *_delivery_faults(doc, repo_dir),
        *_criteria_faults(doc),
        *_size_faults(doc),
        *_notes_faults(doc, milestone, repo_dir),
    ]
    logger.info("story %s: %d fault(s)", story.id, len(faults))
    return faults


__all__ = ["check_story"]
