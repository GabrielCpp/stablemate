import itertools

import pytest

from layered_breaks import folder, joined, replaced
from layered_crud_app import CrudApp
from ostler.layered import checking
from ostler.layered.checking import findings
from ostler.layered.play.session import Session

GROWS = 'id = Field(str, drawn="random", shape="[0-9a-f]{12}", grows=True)'


@pytest.fixture
def book(tmp_path):
    folder(replaced(joined("crud"), 'id = Field(str, drawn="uuid 4")', GROWS), tmp_path / "book")
    return tmp_path / "book"


class Counts(CrudApp):
    """Its ids grow, or go down when `step` is negative."""

    def __init__(self, step):
        super().__init__()
        self.numbers = itertools.count(0x500000000000, step)

    def add(self, title):
        note = super().add(title)
        del self.rows[note["id"]]
        note["id"] = f"{next(self.numbers):012x}"
        self.rows[note["id"]] = note
        return note


@pytest.mark.parametrize(("step", "same"), [(1, True), (-1, False)])
def test_ids_that_grow_are_held_to_it(book, step, same):
    came = Session(checking.opened(book), book, Counts(step)).play()
    found = [one.text for each in came.findings for one in each.differences if "greater than the last" in one.text]

    assert (came.findings == [], found == []) == (same, same)


def test_a_value_that_grows_by_itself_does_not_say_it(tmp_path):
    folder(replaced(joined("crud"), 'drawn="uuid 4"', 'drawn="uuid 7", grows=True'), tmp_path / "book")

    assert any("Field(grows=True) stands on a value with drawn='random'" in each for each in findings(tmp_path / "book"))
