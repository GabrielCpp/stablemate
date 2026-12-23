"""What a play says when a step stops inside the player, before any line of the book is reached."""

import runpy
from pathlib import Path

import pytest
from ostler.book.errors import BookError
from ostler.servicebook.bugs import failure
from ostler.servicebook.seen import Seen, Sight
from ostler.servicebook.values import View


def test_a_control_that_never_shows_is_told_with_no_line_of_the_player():
    try:
        raise BookError('button "Send reply" did not appear on the screen')
    except BookError as stopped:
        finding = failure('Answers "Somebody answers", step 3', stopped)

    told = finding.text()
    assert 'button "Send reply" did not appear on the screen' in told
    assert 'Answers "Somebody answers", step 3' in told
    assert ".py" not in told
    assert "raise " not in told


def test_a_claim_that_fails_says_everything_the_page_showed(tmp_path: Path):
    book = tmp_path / "services" / "desk.py"
    book.parent.mkdir()
    book.write_text("def reads(page, title):\n    assert title in page.seen.names('heading')\n")
    rows = [Seen("option", f"ACME-{at} Paint the fence") for at in range(20)]
    page = View(None, "")
    page.seen = Sight([*rows, Seen("heading", "Paint the gate")])
    with pytest.raises(AssertionError) as broken:
        runpy.run_path(str(book))["reads"](page, "Paint the door")
    finding = failure('Paints "Somebody paints", step 3', broken.value)

    assert finding.service.startswith("did not hold; ")
    assert "title = Paint the door" in finding.service
    assert "ACME-0 Paint the fence | ACME-1 Paint the fence" in finding.service
    assert finding.service.endswith("Paint the gate")
    assert finding.source == "desk.py:2"
