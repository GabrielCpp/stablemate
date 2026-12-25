import shutil

import pytest

from layered_breaks import BOOKS
from ostler.layered import checking
from ostler.layered.play.calling import Came
from ostler.layered.play.session import Session

USAGE = "usage: guest sign NAME | guest list\n"


class GuestApp:
    """The guest book as a program, with one thing done otherwise when `broken` names it."""

    def __init__(self, broken=""):
        self.broken, self.names = broken, []

    def call(self, method, path, headers, body):
        raise AssertionError("this app answers no call")

    def cut(self):
        return False

    def restore(self):
        raise AssertionError("nothing was cut")

    def printed(self):
        return None

    def command(self, words, text="", settings=None):
        if words[1:] == ["list"]:
            return Came(0, "".join(f"{name}\n" for name in self.names) or "Nobody yet.\n")
        if len(words) == 3 and words[1] == "sign":
            return self.sign(words[2].strip())
        if words[1:] == ["sign"]:
            return self.refuse()
        return Came(2, err=USAGE)

    def refuse(self):
        return Came(2, err="A name has 1 to 40 letters.\n")

    def sign(self, name):
        if not 1 <= len(name) <= 40:
            return self.refuse()
        if self.broken == "overwrites":
            self.names = []
        if self.broken == "once" and name in self.names:
            return Came(0, f"Welcome, {name}.\n")
        self.names.insert(0 if self.broken == "first" else len(self.names), name)
        return Came(0, f"Welcome, {name}.\n")


@pytest.fixture
def book(tmp_path):
    folder = tmp_path / "small"
    shutil.copytree(BOOKS / "small", folder)
    (folder / "captures").mkdir(exist_ok=True)
    (folder / "captures" / "guests.txt").write_text("Ana\nBo\n")
    (folder / "captures" / "none.txt").write_text("")
    return folder


def played(book, broken=""):
    return Session(checking.opened(book), book, GuestApp(broken)).play()


def test_a_program_that_adds_each_line_at_the_end_is_green(book):
    came = played(book)

    assert came.findings == []
    assert came.unsaid == {}
    assert ("Read", "AllGuests") in came.reached


@pytest.mark.parametrize("broken", ["overwrites", "once", "first"])
def test_a_line_that_is_not_added_at_the_end_is_found_in_the_list(book, broken):
    assert "Read" in {each.entry for each in played(book, broken).findings}
