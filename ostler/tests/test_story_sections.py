"""One story contract, checked against the document rather than against a stamp."""
from __future__ import annotations

from pathlib import Path

import pytest
from ostler import crud, markdown, registry
from ostler.model import load, section_order_problems

from conftest import present

pytestmark = pytest.mark.usefixtures("minting_root")


def _story(root: Path, notes: bool = False) -> Path:
    """A story whose prose is written but whose last prose section was never added."""
    crud.create_epic(load(root), "e", "E")
    crud.create_story(load(root), "e", "a", "A")
    story_md = present(present(load(root).story_by_slug("a"))[1].story_md)
    text = story_md.read_text(encoding="utf-8")
    text = text.replace("## Context\n", "## Context\n\nExisting context.\n")
    text = text.replace(
        "## Acceptance Criteria\n", "## Acceptance Criteria\n\n- Existing criterion.\n"
    )
    text = text.replace("## Technical Notes\n\n", "")
    text = text.replace(
        "## Implementation Status",
        "Existing prose immediately before status.\n\n## Implementation Status",
    )
    if notes:
        text = text.replace("## Implementation Status", "## Technical Notes\n\n## Implementation Status")
    story_md.write_text(text, encoding="utf-8")
    return story_md


def _stamp(story_md: Path, line: str) -> None:
    text = story_md.read_text(encoding="utf-8")
    story_md.write_text(
        text.replace("status: Not started\n", f"status: Not started\n{line}\n"), encoding="utf-8"
    )


def test_a_stamped_story_and_an_unstamped_one_are_judged_identically(tmp_path: Path) -> None:
    """Byte-identical prose, one carrying the old shape key: one verdict."""
    story_md = _story(tmp_path)
    _, plain = present(load(tmp_path).story_by_slug("a"))

    _stamp(story_md, "storyShape: 1")
    _, stamped = present(load(tmp_path).story_by_slug("a"))

    assert stamped.unwritten_sections == plain.unwritten_sections
    assert stamped.misordered_sections == plain.misordered_sections
    assert stamped.authored is plain.authored is False


def test_removing_a_stale_shape_line_changes_nothing(tmp_path: Path) -> None:
    story_md = _story(tmp_path)
    _stamp(story_md, "storyShape: 2")
    stamped = story_md.read_text(encoding="utf-8")
    _, before = present(load(tmp_path).story_by_slug("a"))

    story_md.write_text(stamped.replace("storyShape: 2\n", ""), encoding="utf-8")
    _, after = present(load(tmp_path).story_by_slug("a"))

    assert after.unwritten_sections == before.unwritten_sections
    assert after.misordered_sections == before.misordered_sections
    assert after.authored is before.authored


def test_a_story_is_unauthored_until_every_required_section_carries_prose(
    tmp_path: Path,
) -> None:
    story_md = _story(tmp_path, notes=True)

    _, story = present(load(tmp_path).story_by_slug("a"))
    assert story.unwritten_sections == ["Technical Notes"]
    assert story.authored is False

    text = story_md.read_text(encoding="utf-8")
    text = text.replace("## Technical Notes\n", "## Technical Notes\n\n`a.py::b` is the seam.\n")
    story_md.write_text(text, encoding="utf-8")

    _, written = present(load(tmp_path).story_by_slug("a"))
    assert written.unwritten_sections == []
    assert written.authored is True


def test_section_order_is_part_of_the_contract(tmp_path: Path) -> None:
    """Presence alone would let a hand-written story and a scaffolded one read differently."""
    story_md = _story(tmp_path, notes=True)
    doc = markdown.split(story_md.read_text(encoding="utf-8"))
    assert section_order_problems(doc, registry.STORY_SECTIONS) == []

    lines = doc.body.split("\n")
    notes = present(doc.find_section("Technical Notes"))
    block = lines[notes.line_start : notes.line_end]
    rest = lines[: notes.line_start] + lines[notes.line_end :]
    at = rest.index(f"## {registry.STORY_SECTIONS[2].heading}")
    doc.replace_body(rest[:at] + block + rest[at:])
    story_md.write_text(doc.render(), encoding="utf-8")

    _, story = present(load(tmp_path).story_by_slug("a"))
    assert story.misordered_sections == [
        "`## Technical Notes` must come after `## Acceptance Criteria`"
    ]
