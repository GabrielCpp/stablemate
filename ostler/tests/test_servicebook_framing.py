"""A page is held to its frame as well as its screen, and to whichever documented reply its own call got."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook import words
from ostler.servicebook.judging import Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.seen import Seen, read_snapshot
from ostler.servicebook.values import Asked, Mismatch, View

BOOK = {
    "shared/__init__.py": "format = 1\n",
    "shared/actors.py": "from ostler.servicebook import Actor\nmember = Actor('member')\n",
    "api/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('api', format=1, about='Api.', app='api', entries=(Entry('http', 'http', address='api'),))\n"),
    "api/plan.py": '''
from typing import Literal
from ostler.servicebook import Answer, Condition, Endpoint
from services.acme.shared.actors import member

class Picked(Answer, code=200):
    picked: bool = True
    plan: str = "<the plan>"

class NotPicked(Answer, code=200):
    picked: bool = False

class GetPlan(Endpoint):
    """Says whether the caller picked a plan."""
    route = "GET /plan"
    choice: Literal["picked", "not picked"] = Condition({"picked": member, "not picked": member})
    source = "api/plan.py::get"

    def result(self) -> Picked | NotPicked:
        return Picked() if self.choice == "picked" else NotPicked()
''',
    "web/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('web', format=1, about='Web.', app='web', entries=(Entry('ui', 'page', address='web'),))\n"),
    "web/home.py": '''
from ostler.servicebook import Action, Frame, From, Gives, GoesTo, Interaction, Part, Screen, Shows
from services.acme.api.plan import GetPlan, NotPicked, Picked
from services.acme.shared.actors import member

class Shell(Frame):
    """The bar above every page."""
    skip = Part("link", "Skip")
    leave = Part("button", "Log out - {actor.email}")

    def result(self) -> Shows:
        return Shows(self.skip) if self.actor is None else Shows(self.skip, self.leave)

class Ready(Gives):
    pass

class Waiting(Gives):
    pass

class LoadPlan(Action):
    """Reads the plan."""
    plan = From(GetPlan, collapse={"ready": (Picked,), "waiting": (NotPicked,)})
    source = "web/home.tsx::load"

    def result(self) -> Ready | Waiting:
        return Ready() if self.plan == "ready" else Waiting()

class Home(Screen):
    """Shows the plan, or asks for one."""
    path = "/"
    frame = Shell
    plan = Part("heading", "Your plan")
    pick = Part("heading", "Pick a plan")
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Home"

    def result(self) -> Shows:
        return Shows(self.plan) if isinstance(self.loaded, Ready) else Shows(self.pick)

class Door(Screen):
    """Asks who is there."""
    path = "/door"
    email = Part("textbox", "Email")
    enter = Part("button", "Enter")
    source = "web/door.tsx::Door"

    def result(self) -> Shows:
        return Shows(self.email, self.enter)

class Invites(Screen):
    """Asks a colleague in."""
    path = "/invites"
    by = member
    email = Part("textbox", "Email")
    send = Part("button", "Send")
    source = "web/invites.tsx::Invites"

    def result(self) -> Shows:
        return Shows(self.email, self.send)

class Enter(Interaction):
    """Says who they are."""
    on, touches = Door, (Door.email, Door.enter)
    source = "web/door.tsx::Door"

    def result(self) -> GoesTo:
        return GoesTo(Home)

class Leave(Interaction):
    """Logs out from the bar."""
    on, touches = Home, (Shell.leave,)
    source = "web/home.tsx::Home"

    def result(self) -> GoesTo:
        return GoesTo(Door)

class Invite(Interaction):
    """Types the email of a colleague."""
    on, touches = Invites, (Invites.email, Invites.send)
    source = "web/invites.tsx::Invites"

    def result(self) -> GoesTo:
        return GoesTo(Home)
''',
}
PICKED, NOT_PICKED = {"picked": True, "plan": "small"}, {"picked": False}
SKIP, LEAVE = '- link "Skip"\n', '- button "Log out - ann@example.com"\n'


class Controls:
    """A browser page that takes every press, and remembers the name of what was pressed."""

    def __init__(self) -> None:
        self.pressed = list[str]()

    def get_by_role(self, role: str, *, name: str, exact: bool) -> Any:
        return SimpleNamespace(fill=lambda _: None, click=lambda: self.pressed.append(name))


class Held(Pages):
    """Pages over a page and a reply that the test states."""

    def __init__(self, library: Library, look: str) -> None:
        self.look = look
        stack = SimpleNamespace(url=lambda _: "http://api.test", parts={}, addresses={})
        player: Any = SimpleNamespace(library=library, judge=Judge(library, lambda *_: View(None, "")), stack=stack,
                                      asked=lambda of, account, sent: Asked(account, sent))
        super().__init__(player)

    def snapshot(self, window: Any) -> list[Seen]:
        return read_snapshot(self.look)

    def address(self, of: Any) -> str:
        return "http://api.test"


@pytest.fixture
def library(tmp_path: Path) -> Library:
    for name, text in BOOK.items():
        file = tmp_path / "services" / "acme" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return Library(tmp_path)


def judged(
    library: Library, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any], look: str, *typed: tuple[str, str]
) -> View:
    """What the player says of the home page, after each (interaction, email) a person typed in the same browser."""
    monkeypatch.setattr("ostler.servicebook.pages.arrived", lambda _, url: ("http://api.test", "/plan"))
    book = library.book("services.acme.web")
    home = next(each for each in book.of(words.Screen) if each.__name__ == "Home")
    text = json.dumps(reply)
    answer = SimpleNamespace(url="http://api.test/plan", status=200, text=lambda: text, request=SimpleNamespace(method="GET"))
    account: Any = SimpleNamespace(known=lambda: {"email": "ann@example.com"})
    window = Open(None, Controls(), answers=[answer])
    pages = Held(library, look)
    for name, email in typed:
        pages.touch(window, next(each for each in book.of(words.Interaction) if each.__name__ == name), {"email": email})
    return pages.judge(window, home, account)


@pytest.mark.parametrize(("reply", "heading"), [(PICKED, "Your plan"), (NOT_PICKED, "Pick a plan")])
@pytest.mark.parametrize("frame", [SKIP, SKIP + LEAVE])
def test_a_page_fits_its_frame_and_the_reply_it_got(
    library: Library, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any], heading: str, frame: str
) -> None:
    assert judged(library, monkeypatch, reply, f'{frame}- heading "{heading}"\n').picked is reply["picked"]


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (NOT_PICKED, SKIP + '- heading "Your plan"\n', 'leaves out heading "Your plan" here'),
    (PICKED, LEAVE + '- heading "Your plan"\n', 'shows link "Skip"'),
    (PICKED, SKIP + '- heading "Your plan"\n- button "Log out - bob@example.com"\n', "names no button"),
])
def test_a_page_that_strays_from_its_frame_or_its_reply_is_refused(
    library: Library, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, monkeypatch, reply, look)
    assert fault in str(refused.value)


def test_the_frame_names_whoever_signed_in_through_that_browser(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    look = SKIP + '- button "Log out - bob@example.com"\n- heading "Your plan"\n'
    judged(library, monkeypatch, PICKED, look, ("Enter", "bob@example.com"))
    with pytest.raises(Mismatch):
        judged(library, monkeypatch, PICKED, look, ("Invite", "bob@example.com"))


def test_a_frame_button_is_pressed_under_the_name_the_person_sees(library: Library) -> None:
    acts = {each.__name__: each for each in library.book("services.acme.web").of(words.Interaction)}
    controls, pages = Controls(), Held(library, "")
    window = Open(None, controls)
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    pages.touch(window, acts["Enter"], {"email": "bob@example.com"})
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    assert controls.pressed == ["Log out - ann@example.com", "Enter", "Log out - bob@example.com"]
