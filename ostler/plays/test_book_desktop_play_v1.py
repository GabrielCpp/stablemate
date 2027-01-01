"""A format 1 book plays the same small real window, on the system the test runs on.

It needs a desktop, Docker for the stack's gate and the `desktop` dependency group, so
`make test-desktop` runs it and the plain suite does not collect it.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.stack import read_stack

BOOK = Path(__file__).with_name("book") / "services"
CODE = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(sys.platform != "linux", reason="requires Docker with Linux containers for the stack's gate")
def test_the_notes_book_plays_its_window_green(tmp_path: Path) -> None:
    shutil.copytree(BOOK, tmp_path / "services")
    sys.path.insert(0, str(tmp_path))
    stack = read_stack(tmp_path / "services" / "stablemate" / "stack" / "stack.yml", {"stablemate": CODE}, tmp_path / "copies")
    library = Library(tmp_path)
    try:
        stack.up()
        report = play_on(stack, library, library.book("services.stablemate.notes"), ())
    finally:
        stack.down()
        sys.path.remove(str(tmp_path))

    assert report.findings == []
    assert report.counts == {"journeys": [5, 5]}
