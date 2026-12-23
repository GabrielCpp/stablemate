"""A small web book whose pages share a frame, and a browser page that shows the text a test states."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.holding import Holding
from ostler.servicebook.judging import Account, Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.seen import Seen, read_snapshot
from ostler.servicebook.values import Asked, View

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

class Kept(Screen):
    """Says whose plan this browser keeps."""
    path = "/kept"
    context = Part("list", "Kept for")
    account = Part("listitem", "Account: {actor.email}", inside=context)
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Kept"

    def result(self) -> Shows:
        return Shows(self.context) if isinstance(self.loaded, Ready) else Shows(self.context, hides=(self.account,))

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

class Desk(Screen):
    """Shows the plan, and sends whoever has none to the door."""
    path = "/desk"
    plan = Part("heading", "Your desk")
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Desk"

    def result(self) -> Shows | GoesTo:
        return Shows(self.plan) if isinstance(self.loaded, Ready) else GoesTo(Door)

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
        player.pages, player.entries = self, SimpleNamespace(holding=Holding(player))

    def snapshot(self, window: Any) -> list[Seen]:
        return read_snapshot(self.look)


def lay_shell(root: Path) -> Library:
    """The book under a root, read whole."""
    for name, text in BOOK.items():
        file = root / "services" / "acme" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return Library(root)


ASKED = SimpleNamespace(method="GET", url="http://api.test/plan", headers={}, post_data=None, failure="net::ERR_EMPTY_RESPONSE")


def answered(reply: dict[str, Any]) -> Any:
    return SimpleNamespace(url="http://api.test/plan", status=200, text=lambda: json.dumps(reply), headers={}, all_headers=dict, request=ASKED)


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
