"""A story minted in a book, shared by the tests that need a real story id."""
from __future__ import annotations

from pathlib import Path

from ostler import crud
from ostler.model import load


def minted_story(book: Path, root: Path) -> str:
    """Create an epic and one story in `book`, found from `root`, fill its four headings, and return the story id."""
    (book / "agents.yml").write_text("repo:\n  id_prefix: X\n", encoding="utf-8")
    crud.create_epic(load(root), "e", "E")
    crud.create_story(load(root), "e", "01-foo", "Foo")
    found = load(root).story_by_slug("01-foo")
    assert found is not None
    story_md = book / found[1].path
    body = story_md.read_text(encoding="utf-8")
    for heading, text in (
        ("Context", "Users need a thing."),
        ("Acceptance Criteria", "- the thing exists"),
        ("Non-Functional Acceptance Criteria", "- the thing is fast"),
        ("Technical Notes", "- the thing is a function"),
    ):
        body = body.replace(f"## {heading}\n\n", f"## {heading}\n\n{text}\n\n", 1)
    story_md.write_text(body, encoding="utf-8")
    return found[1].eid
