from __future__ import annotations

from pathlib import Path

import pytest
from ostler import crud, doctor, registry
from ostler.finding import Finding
from ostler.model import load

from conftest import present

pytestmark = pytest.mark.usefixtures("minting_root")


def _line_epic(root: Path, *, change: str | None, epic_lines: str = "[R1]",
               story_lines: str | None = "[R1]") -> str:
    created = crud.create_epic(load(root), "accounts", "Accounts")
    assert created.ok
    assert crud.create_story(load(root), "accounts", "sign-in", "Sign in", covers=[]).ok
    graph = load(root)
    epic = present(graph.epic_by_ref(created.entity_id))
    epic_md = present(epic.epic_md)
    text = epic_md.read_text(encoding="utf-8").replace("---\n", f"---\nlines: {epic_lines}\n", 1)
    if change is not None:
        text = text.replace("## Seeds", f"## {registry.EPIC_CHANGE_HEADING}\n\n{change}\n\n## Seeds", 1)
    epic_md.write_text(text, encoding="utf-8")
    story_md = present(epic.stories[0].story_md)
    if story_lines is not None:
        story_text = story_md.read_text(encoding="utf-8")
        story_md.write_text(story_text.replace("---\n", f"---\nlines: {story_lines}\n", 1),
                            encoding="utf-8")
    return epic.name


def _findings(root: Path, code: str) -> list[Finding]:
    return [f for f in doctor.run(load(root)).findings if f.code == code]


def test_an_epic_naming_lines_with_a_change_section_needs_no_seed(tmp_path: Path):
    _line_epic(tmp_path, change="Sign-in moves to a one-time code.")

    assert _findings(tmp_path, "unwritten-epic") == []
    assert _findings(tmp_path, "story-covers-no-seed") == []


@pytest.mark.parametrize("change", [None, ""])
def test_an_epic_naming_lines_without_a_filled_change_is_unwritten(tmp_path: Path, change: str | None):
    _line_epic(tmp_path, change=change)

    (finding,) = _findings(tmp_path, "unwritten-epic")
    assert registry.EPIC_CHANGE_HEADING in finding.message
    assert "Delivered Experience" not in finding.message


def test_a_story_naming_no_line_in_a_lines_epic_still_covers_no_seed(tmp_path: Path):
    _line_epic(tmp_path, change="Sign-in moves to a one-time code.", story_lines=None)

    assert len(_findings(tmp_path, "story-covers-no-seed")) == 1


def test_lines_read_from_the_frontmatter(tmp_path: Path):
    name = _line_epic(tmp_path, change="x", epic_lines="[R1, R3]", story_lines="[R2]")

    epic = present(load(tmp_path).epic_by_ref(name))
    assert epic.lines == ["R1", "R3"]
    assert epic.stories[0].lines == ["R2"]


def test_lines_that_are_not_a_list_read_as_empty(tmp_path: Path):
    name = _line_epic(tmp_path, change="x", epic_lines="R1", story_lines="R2")

    epic = present(load(tmp_path).epic_by_ref(name))
    assert epic.lines == []
    assert epic.stories[0].lines == []
