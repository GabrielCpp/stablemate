"""`load_design_pages`: the linked system design pages as a list the story writer reads."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from ostler.system_design import linked

from workhorse_workflows.author.shared.nodes.design import load_design_pages


def _milestone(tmp_path: Path) -> Path:
    folder = tmp_path / "milestone"
    folder.mkdir()
    (folder / "milestone.md").write_text("# M\n", encoding="utf-8")
    return folder


def test_a_milestone_that_links_no_page_says_so(logger: logging.Logger, tmp_path: Path) -> None:
    """This fails when the writer gets an empty list with no word on why."""
    result = load_design_pages(logger, milestone_dir=str(_milestone(tmp_path)), repo_dir=str(tmp_path))

    assert result.text == "The milestone links no system design page."
    assert result.paths == []


def test_no_milestone_folder_says_so(logger: logging.Logger, tmp_path: Path) -> None:
    """This fails when a run with no milestone folder reads a missing file."""
    result = load_design_pages(logger, milestone_dir="", repo_dir=str(tmp_path))

    assert result.text == "The milestone links no system design page."


def test_each_page_is_a_line_with_its_paths_and_the_paths_are_flat_and_unique(
    logger: logging.Logger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This fails when a page that places no code vanishes or a shared path repeats."""
    rows = [
        {"page": "a.md", "title": "A", "paths": ["x/a.py", "x/b.py"]},
        {"page": "b.md", "title": "B", "paths": ["x/b.py"]},
        {"page": "c.md", "title": "C", "paths": []},
    ]
    monkeypatch.setattr(linked, "linked_pages", lambda *_args: rows)

    result = load_design_pages(logger, milestone_dir=str(_milestone(tmp_path)), repo_dir=str(tmp_path))

    assert result.text.split("\n") == [
        "- `a.md` (A): `x/a.py`, `x/b.py`",
        "- `b.md` (B): `x/b.py`",
        "- `c.md` (C): places no code",
    ]
    assert result.paths == ["x/a.py", "x/b.py"]
