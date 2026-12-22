"""A page is held to its frame as well as its screen, and to whichever documented reply its own call got."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook import words
from ostler.servicebook.judging import Account, Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.seen import Seen, placed, read_snapshot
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
from ostler.servicebook import Action, Frame, From, Gives, GoesTo, Interaction, Part, Screen, Shows, Unreachable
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

class Down(Gives):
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

class People(Screen):
    """Lists who may be asked, and who said yes."""
    path = "/people"
    ask = Part("checkbox", "{person} ({mail})")
    allowed = Part("checkbox", "{person}")
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::People"

    def result(self) -> Shows:
        return Shows(self.ask, self.allowed) if isinstance(self.loaded, Ready) else Shows(self.ask)

class Sharing(Screen):
    """Says who may be asked, and says so when there is nobody."""
    path = "/sharing"
    box = Part("group", "Sharing")
    nobody = Part("paragraph", "Nobody to ask.", inside=box)
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Sharing"

    def result(self) -> Shows:
        return Shows(self.box, hides=(self.nobody,)) if isinstance(self.loaded, Ready) else Shows(self.box)

class Merging(Screen):
    """Takes another sheet in, with a list no name tells from the page's own but its place."""
    path = "/merging"
    sheet = Part("combobox", "Sheet")
    box = Part("group", "Merge")
    other = Part("combobox", inside=box)
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Merging"

    def result(self) -> Shows:
        return Shows(self.sheet, self.box) if isinstance(self.loaded, Ready) else Shows(self.sheet)

class CheckPlan(Action):
    """Reads the plan, and says when nothing answers."""
    plan = From(GetPlan, Unreachable, collapse={"read": (Picked, NotPicked), "lost": (Unreachable,)})
    source = "web/home.tsx::check"

    def result(self) -> Ready | Down:
        return Down() if self.plan == "lost" else Ready()

class Status(Screen):
    """Shows whether the server answers."""
    path = "/status"
    well = Part("heading", "All is well")
    down = Part("alert", "Can't reach the server")
    checked: Ready | Down = From(CheckPlan)
    source = "web/home.tsx::Status"

    def result(self) -> Shows:
        return Shows(self.down) if isinstance(self.checked, Down) else Shows(self.well)

class Glance(Screen):
    """Shows the plan's name alone."""
    path = "/glance"
    title = Part("heading", "Glance")
    answered: Picked | NotPicked | Unreachable = From(GetPlan, Unreachable)
    alert = Part("alert", "Try later")
    source = "web/home.tsx::Glance"

    def result(self) -> Shows:
        return Shows(self.title, self.alert) if self.answered == Unreachable else Shows(self.title)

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
        stack = SimpleNamespace(at=lambda _: "http://api.test", addresses=lambda: defaultdict(lambda: "http://api.test"), answering=list)
        player: Any = SimpleNamespace(library=library, judge=Judge(library, lambda *_: View(None, "")), stack=stack,
                                      asked=lambda of, account, sent: Asked(account, sent))
        super().__init__(player)

    def snapshot(self, window: Any) -> list[Seen]:
        return read_snapshot(self.look)


@pytest.fixture
def library(tmp_path: Path) -> Library:
    for name, text in BOOK.items():
        file = tmp_path / "services" / "acme" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return Library(tmp_path)


ASKED = SimpleNamespace(method="GET", url="http://api.test/plan", headers={}, post_data=None, failure="net::ERR_EMPTY_RESPONSE")


def answered(reply: dict[str, Any]) -> Any:
    return SimpleNamespace(url="http://api.test/plan", status=200, text=lambda: json.dumps(reply), headers={}, request=ASKED)


def judged(library: Library, reply: dict[str, Any], look: str, *typed: tuple[str, str], at: str = "Home") -> View:
    """What the player says of the home page, after each (interaction, email) a person typed in the same browser."""
    book = library.book("services.acme.web")
    home = next(each for each in book.of(words.Screen) if each.__name__ == at)
    answer = answered(reply)
    account = Account(words.Actor("member"), None, told={"email": "ann@example.com"})
    window = Open(None, Controls(), answers=[answer])
    pages = Held(library, look)
    for name, email in typed:
        pages.touch(window, next(each for each in book.of(words.Interaction) if each.__name__ == name), {"email": email})
    return pages.judge(window, home, account)


@pytest.mark.parametrize(("reply", "heading"), [(PICKED, "Your plan"), (NOT_PICKED, "Pick a plan")])
@pytest.mark.parametrize("frame", [SKIP, SKIP + LEAVE, SKIP + "- paragraph\n"])
def test_a_page_fits_its_frame_and_the_reply_it_got(
    library: Library, reply: dict[str, Any], heading: str, frame: str
) -> None:
    assert judged(library, reply, f'{frame}- heading "{heading}"\n').picked is reply["picked"]


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (NOT_PICKED, SKIP + '- heading "Your plan"\n', 'leaves out heading "Your plan" here'),
    (PICKED, LEAVE + '- heading "Your plan"\n', 'shows link "Skip"'),
    (PICKED, SKIP + '- heading "Your plan"\n- button "Log out - bob@example.com"\n', "names no button"),
    (PICKED, SKIP + '- heading "Your plan"\n- paragraph: Due today.\n', "names no paragraph"),
])
def test_a_page_that_strays_from_its_frame_or_its_reply_is_refused(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look)
    assert fault in str(refused.value)


ASK = '- checkbox "Ann (ann@example.com)"\n'
ALLOWED = '- checkbox "Ann"\n'


@pytest.mark.parametrize(("reply", "look"), [(NOT_PICKED, ASK), (PICKED, ASK + ALLOWED)])
def test_a_name_two_parts_fit_is_the_narrower_ones(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="People")


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, ASK, 'shows checkbox "{person}"'),
    (PICKED, ALLOWED, 'shows checkbox "{person} ({mail})"'),
    (NOT_PICKED, ASK + ALLOWED, 'leaves out checkbox "{person}" here'),
])
def test_a_narrower_part_neither_hides_nor_stands_in_for_the_other(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="People")
    assert fault in str(refused.value)


BOX, NOBODY = '- group "Sharing":\n', "  - paragraph: Nobody to ask.\n"


@pytest.mark.parametrize(("reply", "look"), [(PICKED, BOX), (NOT_PICKED, BOX + NOBODY)])
def test_a_part_inside_a_shown_one_is_due_unless_the_case_hides_it(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="Sharing")


SHEET, MERGE, OTHER = '- combobox "Sheet"\n', '- group "Merge":\n', "  - combobox\n"


@pytest.mark.parametrize(("reply", "look"), [(PICKED, SHEET + MERGE + OTHER), (NOT_PICKED, SHEET)])
def test_a_control_outside_a_group_is_not_the_nameless_one_inside_it(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="Merging")


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, SHEET + MERGE, 'shows combobox inside group "Merge"'),
    (NOT_PICKED, SHEET + MERGE + OTHER, 'leaves out group "Merge", combobox inside group "Merge" here'),
    (PICKED, SHEET + MERGE + OTHER + '- combobox "Unit"\n', 'names no combobox "Unit"'),
])
def test_a_control_in_the_wrong_place_is_refused(library: Library, reply: dict[str, Any], look: str, fault: str) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="Merging")
    assert fault in str(refused.value)


def test_a_flat_window_tells_what_a_group_holds_by_its_place() -> None:
    box = words.Part("group", "Merge")
    inner, outer = Seen("combobox", "Sheet", box=(10, 10, 20, 20)), Seen("combobox", "Sheet", box=(10, 60, 20, 70))
    seen = [Seen("group", "Merge", box=(0, 0, 50, 50)), inner, outer]
    held, free = words.Part("combobox", "Sheet", inside=box), words.Part("combobox", "Sheet")
    assert [id(each) for each in placed(held, seen)] == [id(inner)]
    assert [id(each) for each in placed(free, seen, [held])] == [id(outer)]


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, BOX + NOBODY, 'leaves out paragraph "Nobody to ask." inside group "Sharing" here'),
    (NOT_PICKED, BOX, 'shows paragraph "Nobody to ask."'),
])
def test_a_hidden_part_that_shows_and_a_due_one_that_does_not_are_refused(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="Sharing")
    assert fault in str(refused.value)


def test_the_frame_names_whoever_signed_in_through_that_browser(library: Library) -> None:
    look = SKIP + '- button "Log out - bob@example.com"\n- heading "Your plan"\n'
    judged(library, PICKED, look, ("Enter", "bob@example.com"))
    with pytest.raises(Mismatch):
        judged(library, PICKED, look, ("Invite", "bob@example.com"))


def test_a_frame_button_is_pressed_under_the_name_the_person_sees(library: Library) -> None:
    acts = {each.__name__: each for each in library.book("services.acme.web").of(words.Interaction)}
    controls, pages = Controls(), Held(library, "")
    window = Open(None, controls)
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    pages.touch(window, acts["Enter"], {"email": "bob@example.com"})
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    assert controls.pressed == ["Log out - ann@example.com", "Enter", "Log out - bob@example.com"]


def left_on(library: Library, screen: str, look: str, *came: Any) -> None:
    """Judges an open page after what came back for its calls, in order. A bare request is one nothing answered."""
    shown = next(each for each in library.book("services.acme.web").of(words.Screen) if each.__name__ == screen)
    pages, window = Held(library, look), Open(None, None)
    for each in came:
        window.answers.append(each) if hasattr(each, "status") else window.lose(each)
    pages.judge(window, shown, Account(words.Actor("member"), None))


WELL, DOWN = '- heading "All is well"\n', '- alert: Can\'t reach the server\n'
GAVE_UP = SimpleNamespace(method="GET", url="http://api.test/plan", failure="net::ERR_ABORTED")


@pytest.mark.parametrize(("screen", "look", "came"), [
    ("Status", DOWN, [answered(PICKED), ASKED]),
    ("Status", WELL, [ASKED, answered(PICKED)]),
    ("Status", WELL, [answered(PICKED), GAVE_UP]),
    ("Glance", '- heading "Glance"\n- alert: Try later\n', [answered(PICKED), ASKED]),
    ("Home", SKIP + '- heading "Your plan"\n', [answered(PICKED), ASKED]),
])
def test_an_open_page_is_held_to_the_newest_call_whether_or_not_it_was_answered(
    library: Library, screen: str, look: str, came: list[Any]
) -> None:
    left_on(library, screen, look, *came)


def test_a_page_that_hides_a_lost_call_is_refused(library: Library) -> None:
    with pytest.raises(Mismatch) as refused:
        left_on(library, "Status", WELL, answered(PICKED), ASKED)
    assert 'leaves out heading "All is well"' in str(refused.value)
