"""A screen's action that no journey takes is a hole in the book, and a control nobody presses is worth a look."""

from __future__ import annotations

from pathlib import Path

import pytest

from servicebook_desk import alone, lay_typed
from servicebook_frames import BOOK

from ostler.servicebook.untaken import untaken

JOURNEYS = '''
from ostler.servicebook import Journey
from services.acme.shared.actors import member
from services.acme.web.home import Enter, Invite

class ComeIn(Journey):
    """Somebody comes in, and asks a colleague."""
    def steps(self):
        yield Enter.by(member)
        yield Invite.by(member)
'''
UNSEEN = '''
from ostler.servicebook import Unseen
from services.acme.web.home import Leave

leaving = Unseen(Leave, "the bar hides it on this machine", kind="device")
'''


def told(root: Path, capsys: pytest.CaptureFixture[str], **files: str) -> tuple[int, str]:
    with alone():
        library = lay_typed(root, "acme", {**BOOK, "web/proving/journeys.py": JOURNEYS, **files})
        code = untaken(library, library.book("services.acme.web"))
    return code, capsys.readouterr().out


def test_an_interaction_no_journey_takes_is_named_and_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, said = told(tmp_path, capsys)

    assert code == 1
    assert "## Interactions no journey takes\n- Leave: Logs out from the bar.\n" in said
    assert "- Enter" not in said


def test_an_interaction_the_book_says_cannot_be_seen_is_no_hole(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, said = told(tmp_path, capsys, **{"web/proving/unseen.py": UNSEEN})

    assert code == 0
    assert "- Leave" not in said


def test_a_control_no_interaction_presses_is_listed_and_does_not_fail(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, said = told(tmp_path, capsys, **{"web/proving/unseen.py": UNSEEN})

    listed = said.partition("## Controls no interaction presses\n")[2]
    assert code == 0
    assert '- Shell.skip: link "Skip"\n' in listed
    assert "Door.email" not in listed
