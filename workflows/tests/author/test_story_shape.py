"""`check_story`: each rule of the Story Shape page, one test each."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from _milestones import write_design_page
from workhorse._vendor.stablemate_core import books
from workhorse_workflows.author.story_shape.story_shape import check_story
from workhorse_workflows.author.story_split.value import Story
from workhorse_workflows.kit import find_book_package, find_book_root

GOOD = """---
lines: [R1]
---
# Sign in

## Dependencies

(none)

## Fixtures

(none)

## Context

A holder signs in with an email and a password.

## Acceptance Criteria

- The holder reaches the account page after a valid sign in.
- A wrong password shows an error.

## Technical Notes

- `README.md`: the sign in form goes beside it.

## Implementation Status

- **Status**: Not started
"""


def _story(tmp_path: Path, text: str) -> Story:
    path = tmp_path / "story.md"
    path.write_text(text, encoding="utf-8")
    return Story(id="s1", title="Sign in", path=str(path), lines=["R1"])


def _faults(repo: Path, logger: logging.Logger, story: Story) -> list[str]:
    return check_story(logger, story, repo_dir=str(repo))


def test_a_story_of_the_shape_passes(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    assert _faults(repo, logger, _story(tmp_path, GOOD)) == []


def test_a_missing_file_is_one_fault(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    story = Story(id="s1", title="t", path=str(tmp_path / "none.md"), lines=["R1"])
    faults = _faults(repo, logger, story)
    assert len(faults) == 1
    assert "missing" in faults[0]


def test_a_story_without_a_title_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("# Sign in\n\n", "")
    assert any("title" in f for f in _faults(repo, logger, _story(tmp_path, text)))


@pytest.mark.parametrize("heading", ["Context", "Acceptance Criteria", "Technical Notes"])
def test_a_missing_section_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path, heading: str) -> None:
    text = GOOD.replace(f"## {heading}", "## Other")
    assert any(heading in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_no_acceptance_line_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("- The holder reaches the account page after a valid sign in.\n- A wrong password shows an error.\n", "Nothing.\n")
    assert any("holds 0 lines" in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_eight_acceptance_lines_are_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    many = "".join(f"- Line {n} holds.\n" for n in range(8))
    text = GOOD.replace("- The holder reaches the account page after a valid sign in.\n- A wrong password shows an error.\n", many)
    assert any("holds 8 lines" in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_a_story_over_350_words_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("A holder signs in with an email and a password.", "word " * 360)
    assert any("350" in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_a_note_that_is_not_a_list_line_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("- `README.md`: the sign in form goes beside it.", "Edit the README.")
    assert any("list lines" in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_a_note_naming_no_file_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("`README.md`", "the readme")
    assert any("names no file" in f for f in _faults(repo, logger, _story(tmp_path, text)))


def test_a_note_naming_an_absent_file_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    text = GOOD.replace("`README.md`", "`src/nowhere.py`")
    assert any("src/nowhere.py" in f for f in _faults(repo, logger, _story(tmp_path, text)))


@pytest.fixture
def api_book(repo: Path) -> None:
    folder = find_book_root(repo) / books.package_folder(find_book_package(repo)) / "api"
    folder.mkdir(parents=True)
    (folder / "service.py").write_text('"""The api book."""\n', encoding="utf-8")


@pytest.mark.usefixtures("api_book")
def test_a_story_that_does_not_say_its_services_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    faults = _faults(repo, logger, _story(tmp_path, GOOD))
    assert len(faults) == 1
    assert "no `services:` list" in faults[0]
    assert "api" in faults[0]


@pytest.mark.usefixtures("api_book")
@pytest.mark.parametrize("named", ["[api]", "[]"])
def test_a_story_that_says_its_services_passes(repo: Path, logger: logging.Logger, tmp_path: Path, named: str) -> None:
    assert _faults(repo, logger, _story(tmp_path, GOOD.replace("lines: [R1]", f"lines: [R1]\nservices: {named}"))) == []


@pytest.mark.usefixtures("api_book")
def test_a_service_with_no_book_is_refused(repo: Path, logger: logging.Logger, tmp_path: Path) -> None:
    faults = _faults(repo, logger, _story(tmp_path, GOOD.replace("lines: [R1]", "lines: [R1]\nservices: [billing]")))
    assert faults == ["`services:` names `billing`, and the books are api"]


def test_a_story_names_what_it_delivers_once_the_code_has_design_pages(
    repo: Path, logger: logging.Logger, tmp_path: Path
) -> None:
    page = write_design_page(repo)

    assert "no `delivers:` list" in _faults(repo, logger, _story(tmp_path, GOOD))[0]
    assert _faults(repo, logger, _story(tmp_path, GOOD.replace("lines: [R1]", f'lines: [R1]\ndelivers: ["{page}#signinemail"]'))) == []
    assert "names no use case or section" in _faults(
        repo, logger, _story(tmp_path, GOOD.replace("lines: [R1]", f'lines: [R1]\ndelivers: ["{page}#signup"]')))[0]
