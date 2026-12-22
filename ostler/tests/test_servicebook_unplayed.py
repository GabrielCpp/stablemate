"""A use case nothing plays is told wherever a person looks, and only the book that owes it fails."""

from __future__ import annotations

from pathlib import Path

import pytest

from servicebook_desk import BOOK, MODULE, desk_stack
from test_servicebook_scenarios import MANUAL, manual, opened, root

from ostler.servicebook import checking
from ostler.servicebook.scenarios import scenarios

__all__ = ["root"]
U2 = "\n    U2. A writer wants a note gone.\n\n    1. Throw it away. The note is gone.\n"
PAGED = """
    from ostler.book import Entry, Service

    service = Service("web", about="Shows the notes.", app="web", entries=(Entry("ui", "page", address="web"),))
    """


def test_check_tells_a_use_case_nothing_plays(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    manual(root, MANUAL + U2)
    library = opened(root)

    checking.check(library, library.book(MODULE), lambda *_: desk_stack(root, "http://localhost:1"), None)

    assert "note: systems/desk/manuals/notes.md: U2 has no scenario" in capsys.readouterr().out


def test_a_book_beside_the_pages_names_what_the_pages_owe(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    web = root / "services" / "desk" / "web"
    web.mkdir(parents=True)
    (web / "__init__.py").write_text("")
    (web / "service.py").write_text("\n".join(line[4:] for line in PAGED.splitlines()))
    library = opened(root, "", BOOK)

    assert scenarios(library, library.book(MODULE)) == 0
    assert "U1 has no scenario: A writer who forgets things wants a note kept. (services.desk.web answers for it)" in capsys.readouterr().out
    assert scenarios(library, library.book("services.desk.web")) == 1
