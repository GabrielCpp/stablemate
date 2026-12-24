"""A person who opens a page behind a login signs in on the way, and a journey can tell that they did."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook.browsing import Open
from ostler.servicebook import expecting, signing
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.pages import Pages
from ostler.servicebook.seen import Seen, read_snapshot
from ostler.servicebook.values import Asked, View

FILES = {
    "shared/__init__.py": "format = 1\n",
    "web/service.py": (
        "from ostler.servicebook import Actor, Entry, Service\n"
        "page = Entry('page', 'page', address='web')\n"
        "service = Service('web', format=1, about='Shows notes.', app='web', entries=(page,))\n"
        "reader = Actor('reader')\n"
    ),
    "web/pages.py": (
        "from __future__ import annotations\n"
        "from typing import Literal\n"
        "from ostler.servicebook import Condition, GoesTo, Interaction, Part, Screen, Shows\n"
        "from .service import reader\n\n"
        "class SignInPage(Screen):\n"
        "    path = '/login'\n"
        "    email = Part('textbox', 'Email')\n"
        "    send = Part('button', 'Continue')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.email, self.send)\n\n"
        "class SignIn(Interaction):\n"
        "    on = SignInPage\n"
        "    touches = (SignInPage.email, SignInPage.send)\n\n"
        "    def result(self) -> Shows:\n        return Shows()\n\n"
        "class Help(Screen):\n"
        "    path = '/help'\n"
        "    title = Part('heading', 'Help')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.title)\n\n"
        "class Notes(Screen):\n"
        "    path = '/'\n"
        "    by = reader\n"
        "    title = Part('heading', 'Notes')\n\n"
        "    def result(self) -> GoesTo | Shows:\n"
        "        if self.actor != reader:\n            return GoesTo(SignInPage)\n"
        "        return Shows(self.title)\n\n"
        "class NoCopy(Screen):\n"
        "    path = '/kept'\n"
        "    leave = Part('link', 'Leave')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.leave)\n\n"
        "class Leave(Interaction):\n"
        "    on = NoCopy\n"
        "    touches = (NoCopy.leave,)\n\n"
        "    def result(self) -> GoesTo:\n        return GoesTo(SignInPage)\n\n"
        "class Kept(Screen):\n"
        "    path = '/kept'\n"
        "    by = reader\n"
        "    title = Part('heading', 'Kept')\n\n"
        "    def result(self) -> GoesTo | Shows:\n"
        "        if self.actor != reader:\n            return GoesTo(NoCopy)\n"
        "        return Shows(self.title)\n\n"
        "class Plan(Screen):\n"
        "    path = '/plan'\n"
        "    by = reader\n"
        "    title = Part('heading', 'Plan')\n"
        "    account: Literal['complete', 'incomplete'] = Condition({'complete': reader, 'incomplete': reader}, code='a.tsx::A')\n\n"
        "    def result(self) -> GoesTo | Shows:\n"
        "        if self.actor != reader:\n            return GoesTo(SignInPage)\n"
        "        if self.account == 'incomplete':\n            return GoesTo(Help)\n"
        "        return Shows(self.title)\n"
    ),
}
LOGIN = ("/login", '- textbox "Email"\n- button "Continue"')
NOTES = ("/", '- heading "Notes"')
BLANK = ("/", "- paragraph")


class Tab:
    """A page that asks for a sign-in until the button is pressed, or shows what a test says it shows."""

    def __init__(self, first: tuple[str, str], then: tuple[str, str]) -> None:
        self.at, self.then, self.asked = first, then, ""
        self.typed = dict[str, str]()

    @property
    def url(self) -> str:
        return f"https://notes.test{self.at[0]}"

    def goto(self, _: str) -> None:
        pass

    def wait_for_timeout(self, _: float) -> None:
        pass

    def get_by_role(self, role: str, **_: Any) -> Tab:
        self.asked = role
        return self

    def fill(self, text: str) -> None:
        self.typed[self.asked] = text

    def click(self) -> None:
        self.at = self.then


class Browser(Pages):
    def __init__(self, root: Path, first: tuple[str, str], then: tuple[str, str] = NOTES) -> None:
        for name, body in FILES.items():
            path = root / "services/signed" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        library = Library(root)
        self.book = library.book("services.signed.web").elements
        self.reader = import_module("services.signed.web.service").reader
        account = Account(self.reader, None, told={"email": "ann@example.com"})
        player: Any = SimpleNamespace(
            library=library, past=lambda failed: failed.view, stack=SimpleNamespace(at=lambda _: "https://notes.test", addresses=lambda: {"web": "https://notes.test"}), judge=SimpleNamespace(outcomes=Outcomes(library)), account=lambda _: account,
            asked=lambda _, who, sent: Asked(who, sent, {}))
        super().__init__(player)
        self.tab = Tab(first, then)
        self.judged = list[Any]()

    def credited(self, name: str) -> set[str]:
        return self.player.judge.outcomes.seen.get(id(self.book[name]), set())

    def opens(self, name: str, **case: str) -> View:
        of, outcomes = self.book[name], self.player.judge.outcomes
        with expecting.arranging(outcomes, expecting.named(outcomes, of, of.case(**case) if case else None)):
            return self.show(of, self.reader)

    def _new_window(self) -> Any:
        return Open(SimpleNamespace(close=lambda: None), self.tab)

    def snapshot(self, window: Any) -> list[Seen]:
        return read_snapshot(window.page.at[1])

    def read(self, window: Any, of: Any, actor: Any) -> View:
        self.judged.append(of)
        return View(None, "")


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(signing, "SHOWS_SECONDS", 0.2)


def test_a_person_sent_to_sign_in_does_so_and_the_answer_says_it(tmp_path: Path) -> None:
    browser = Browser(tmp_path, LOGIN)
    page = browser.show(browser.book["Notes"], browser.reader)
    assert browser.tab.typed == {"textbox": "ann@example.com"}
    assert page.passed == (browser.book["SignInPage"],)


def test_a_person_still_signed_in_passes_no_screen(tmp_path: Path) -> None:
    browser = Browser(tmp_path, NOTES)
    assert browser.show(browser.book["Notes"], browser.reader).passed == ()
    assert browser.tab.typed == {}


def test_a_sign_in_that_does_not_come_back_is_a_failure(tmp_path: Path) -> None:
    browser = Browser(tmp_path, LOGIN, LOGIN)
    with pytest.raises(Failed) as stopped:
        browser.show(browser.book["Notes"], browser.reader)
    assert stopped.value.mismatch.book == "comes back to Notes"


def test_a_stranger_who_is_shown_the_page_is_a_failure(tmp_path: Path) -> None:
    Browser(tmp_path, LOGIN).stranger(Library(tmp_path).book("services.signed.web").elements["Notes"])
    open_to_all = Browser(tmp_path, NOTES)
    with pytest.raises(Failed) as stopped:
        open_to_all.stranger(open_to_all.book["Notes"])
    assert stopped.value.mismatch.book == "shows SignInPage"


def test_a_stranger_who_sees_the_page_flash_before_the_sign_in_lands_there(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    browser = Browser(tmp_path, NOTES, LOGIN)
    monkeypatch.setattr(browser.tab, "wait_for_timeout", lambda _: browser.tab.click())
    asks = browser.perform(browser.book["Notes"], None, {}).seen
    assert asks is not None and asks.has("textbox", "Email")
    assert any("SignInPage" in each for each in browser.credited("Notes"))


def test_a_page_with_no_field_to_fill_is_no_sign_in(tmp_path: Path) -> None:
    browser = Browser(tmp_path, BLANK)
    assert signing.doors(browser.player, browser.book["Notes"]) == [browser.book["SignInPage"]]
    assert signing.doors(browser.player, browser.book["Help"]) == []


def test_a_screen_at_the_same_address_that_asks_nobody_is_no_way_in(tmp_path: Path) -> None:
    browser = Browser(tmp_path, ("/kept", '- heading "Kept"'))
    assert browser.show(browser.book["Kept"], browser.reader).passed == ()


def test_a_journey_reads_what_a_person_with_no_account_is_shown(tmp_path: Path) -> None:
    browser = Browser(tmp_path, LOGIN)
    asks = browser.perform(browser.book["Notes"], None, {}).seen
    assert asks is not None and asks.has("textbox", "Email")
    assert browser.tab.typed == {}

    let_in = Browser(tmp_path, NOTES)
    shown = let_in.perform(let_in.book["Notes"], None, {}).seen
    assert shown is not None and shown.has("heading", "Notes")


@pytest.mark.parametrize(("name", "said"), [("Help", "sent to no sign-in screen"), ("SignIn", "has nobody to act")])
def test_a_journey_that_asks_with_no_account_where_none_is_missed_says_so(tmp_path: Path, name: str, said: str) -> None:
    browser = Browser(tmp_path, NOTES)
    with pytest.raises(BookError, match=said):
        browser.perform(browser.book[name], None, {})


HELP = ("/help", '- heading "Help"')
PLAN = ("/plan", '- heading "Plan"')


@pytest.mark.parametrize("open_it", [
    lambda browser: browser.perform(browser.book["Notes"], None, {}),
    lambda browser: browser.show(browser.book["Notes"], browser.reader),
], ids=["with no account", "signing in on the way"])
def test_the_sign_in_a_screen_sends_a_person_to_counts_as_seen(tmp_path: Path, open_it: Any) -> None:
    browser = Browser(tmp_path, LOGIN)
    open_it(browser)
    assert any("SignInPage" in each for each in browser.credited("Notes"))


def test_a_person_sent_on_as_the_step_expects_stands_on_the_screen_they_reach(tmp_path: Path) -> None:
    browser = Browser(tmp_path, HELP)
    browser.opens("Plan", account="incomplete")
    assert browser.judged == [browser.book["Help"]]
    assert any("Help" in each for each in browser.credited("Plan"))


def test_a_person_who_is_not_sent_on_as_the_step_expects_is_judged_on_the_screen_they_asked_for(tmp_path: Path) -> None:
    browser = Browser(tmp_path, PLAN)
    browser.opens("Plan", account="incomplete")
    assert browser.judged == [browser.book["Plan"]]
    assert browser.credited("Plan") == set()


def test_a_redirect_the_step_does_not_expect_is_not_followed(tmp_path: Path) -> None:
    browser = Browser(tmp_path, HELP)
    browser.opens("Plan")
    assert browser.judged == [browser.book["Plan"]]
    assert browser.credited("Plan") == set()
