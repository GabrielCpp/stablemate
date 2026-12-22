"""The parts a frame shows are held to what the calls of the frame itself were answered."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_servicebook_framing import BOOK, NOT_PICKED, PICKED, Controls, Held, answered

from ostler.servicebook import words
from ostler.servicebook.calls import Heard
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Open
from ostler.servicebook.values import Mismatch

SHELL = '''
from ostler.servicebook import Frame, From, Interaction, Part, Screen, Shows
from services.acme.api.plan import GetPlan, NotPicked, Picked

class Rail(Frame):
    """The rail beside the page, which reads the plan itself."""
    upgrade = Part("link", "Upgrade")
    trial = Part("paragraph", "On trial")
    plan = From(GetPlan, collapse={"paid": (Picked,), "trial": (NotPicked,)})
    source = "web/rail.tsx::Rail"

    def result(self) -> Shows:
        return Shows(self.upgrade) if self.plan == "paid" else Shows(self.trial)

class About(Screen):
    """Says what the product is, and calls nothing."""
    path = "/about"
    frame = Rail
    title = Part("heading", "About")
    more = Part("button", "More")
    text = Part("paragraph", "Made by hand.")
    source = "web/about.tsx::About"

    def result(self) -> Shows:
        return Shows(self.title, self.more)

class ReadMore(Interaction):
    """Opens the rest of the text."""
    on, touches = About, (About.more,)
    source = "web/about.tsx::About"

    def result(self) -> Shows:
        return Shows(About.title, About.more, About.text)
'''
TITLE, TEXT = '- heading "About"\n- button "More"\n', "- paragraph: Made by hand.\n"
RAILS = {"paid": '- link "Upgrade"\n', "trial": "- paragraph: On trial\n"}
REPLIES: dict[str, dict[str, Any]] = {"paid": PICKED, "trial": NOT_PICKED}


@pytest.fixture
def library(tmp_path: Path) -> Library:
    for name, text in {**BOOK, "web/about.py": SHELL}.items():
        file = tmp_path / "services" / "acme" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return Library(tmp_path)


def opened(library: Library, plan: str, act: bool, shown: str) -> None:
    """Judges the page, or what the press on it shows, after the rail alone read this plan."""
    [about] = [each for each in library.book("services.acme.web").of(words.Screen) if each.__name__ == "About"]
    [more] = [each for each in library.book("services.acme.web").of(words.Interaction) if each.__name__ == "ReadMore"]
    look = RAILS[shown] + TITLE + (TEXT if act else "")
    pages, window = Held(library, look), Open(None, Controls(), answers=[answered(REPLIES[plan])])
    account = Account(words.Actor("member"), None)
    if not act:
        pages.judge(window, about, account)
        return
    heard = Heard(len(window.answers))
    [row] = pages.calls.rows(more, heard, account)
    pages._fits(window, more, row, heard, account, pages.glance(window))


@pytest.mark.parametrize("act", [False, True], ids=["opened", "pressed"])
@pytest.mark.parametrize("plan", ["paid", "trial"])
def test_the_frame_shows_the_case_its_own_call_was_answered(library: Library, plan: str, act: bool) -> None:
    opened(library, plan, act, plan)


@pytest.mark.parametrize("act", [False, True], ids=["opened", "pressed"])
@pytest.mark.parametrize(("plan", "shown"), [("paid", "trial"), ("trial", "paid")])
def test_a_frame_that_shows_another_case_is_refused(library: Library, plan: str, shown: str, act: bool) -> None:
    with pytest.raises(Mismatch):
        opened(library, plan, act, shown)
