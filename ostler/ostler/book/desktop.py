"""A desktop app's window for the surfaces that are desktop screens, on Linux, Windows and macOS. The driver plays it in the
`Session` of the system it runs on. It reads the window's accessibility tree and acts on it through one resident helper,
which answers in one set of role and state words, so a book never names a system.

Every wait is on a condition read from the session or the tree. No wait is on a clock."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, Callable, Mapping, TypeVar

from ostler.book.announcements import Announcements, Hearing
from ostler.book.desktopsession import session_of
from ostler.book.desktopsession.session import Session
from ostler.book.desktopscroll import Scrolling
from ostler.book.desktopsize import Sizing
from ostler.book.desktopvideo import Filming
from ostler.book.errors import BookError, Unhealthy
from ostler.book.listjudge import ListJudge
from ostler.book.nodedriver import NodeDriver
from ostler.book.nodes import Node
from ostler.book.pointing import covered, holds, place_beside, place_inside
from ostler.book.processgroup import alone, end
from ostler.book.proxy import Recording
from ostler.book.screen import ROLES, Component

KINDS = {
    "textbox": {"entry", "password text", "text", "editbar", "terminal"},
    "button": {"push button", "toggle button", "button"},
    "combobox": {"combo box"},
    "checkbox": {"check box"},
    "radio": {"radio button"},
    "slider": {"slider"},
    "spinbutton": {"spin button"},
    "menuitem": {"menu item", "check menu item", "radio menu item"},
    "link": {"link"},
    "listbox": {"list box"},
    "option": {"list item", "table row", "tree item"},
    "heading": {"heading"},
    "alert": {"alert", "notification"},
    "alertdialog": {"alert dialog"},
    "progressbar": {"progress bar"},
    "tab": {"page tab"},
    "img": {"image", "icon"},
    "form": {"form"},
}
SECRET_ROLES = {"password text"}
STANDING_LISTS = {"list box", "list", "tree", "table"}

Got = TypeVar("Got")


@dataclass(frozen=True)
class Accessible(Node):
    """A node of the window's accessibility tree: where it sits in the tree, its role, its states and its actions. `unread`
    holds the states the app's system tells nothing of for it. `hint` is the description it carries beside its name, or
    the text an empty box shows where the system tells it."""

    path: tuple[int, ...] = ()
    role: str = ""
    states: frozenset[str] = field(default_factory=frozenset)
    actions: tuple[str, ...] = ()
    unread: frozenset[str] = field(default_factory=frozenset)
    hint: str = ""


def accessible(raw: Mapping[str, Any]) -> Accessible:
    """The node the helper describes as `raw`."""
    text = str(raw.get("text") or "")
    hint = str(raw.get("description") or "").strip()
    names = tuple(dict.fromkeys(name for name in (str(raw.get("name") or "").strip(), hint, text.strip()) if name))
    states = frozenset(raw.get("states") or ())
    box = raw.get("box") or (0, 0, 0, 0)
    role = str(raw.get("role") or "")
    return Accessible(str(raw.get("id") or ""), names, role, (int(box[0]), int(box[1]), int(box[2]), int(box[3])),
                      "enabled" in states or "sensitive" in states, text, tuple(raw.get("path") or ()), role, states,
                      tuple(raw.get("actions") or ()), frozenset(raw.get("unread") or ()),
                      hint or str(raw.get("placeholder") or "").strip())


class Gone(BookError):
    """The window drew itself again since it was read, so the node a request names is no longer there. Nothing was done."""


class Desktop(Filming, Hearing, Sizing, Scrolling, NodeDriver):
    """Same verbs as `Browser`, aimed at a desktop app's window. `command` is the app's argv and `env` the variables it
    adds to the session's. In both, `{home}` is a folder that is new at each `clear()`, so the app starts with no saved
    state. `keyring` gives an app that keeps a secret a store that holds none, and `secrets` is the name it saves them
    under, for a system with one store per person."""

    watcher = "a desktop app"

    def __init__(self, command: tuple[str, ...], env: Mapping[str, str] | None = None, lang: str = "", keyring: bool = False,
                 timeout: float = 30.0, secrets: str = ""):
        self.command = command
        self.env = dict(env or {})
        self.lang = lang
        self.keyring = keyring
        self.secrets = secrets
        self.timeout = timeout
        self.lists = ListJudge()
        self.announcements = Announcements()
        self.recording: Recording | None = None
        self.marked = 0
        self.typed: dict[str, str] = {}
        self.hidden: set[str] = set()
        self.root: Path | None = None
        self.home: Path | None = None
        self.locked = False
        self.session: Session | None = None
        self.app: subprocess.Popen[bytes] | None = None
        self.helper: subprocess.Popen[str] | None = None

    def start(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="ostler-desktop-"))
        self.session = session_of()(self.root, self.log, self.until, self.keyring, self.secrets)
        try:
            missing = self.session.missing()
            if missing:
                raise Unhealthy("a desktop book runs the app in a session of its own, and this machine lacks " + ", ".join(missing))
            self.session.open()
            self.helper = subprocess.Popen(self.session.helper(), env=self.session.env, stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=self.log("helper"), text=True, encoding="utf-8", **alone())
        except BaseException:
            self.stop()
            raise

    def opened_session(self) -> Session:
        if self.session is None:
            raise BookError("the desktop session is not started")
        return self.session

    def log(self, name: str) -> IO[bytes]:
        assert self.root is not None
        return (self.root / f"{name}.log").open("ab")

    def until(self, holds: Callable[[], Got], failed: str) -> Got:
        """Reads `holds` again until it returns something true, and returns it. A session that does not come up within
        the driver's limit fails naming what it waited for, with the tail of each log the session wrote."""
        deadline = time.monotonic() + self.timeout
        while True:
            got = holds()
            if got:
                return got
            if self.app is not None and self.app.poll() is not None:
                raise BookError(f"{failed}: the app exited with {self.app.returncode}" + self.logs())
            if time.monotonic() > deadline:
                raise BookError(failed + self.logs())

    def logs(self) -> str:
        if self.root is None:
            return ""
        tails = [f"{log.name}: {log.read_text(errors='replace').strip()[-600:]}" for log in sorted(self.root.glob("*.log"))
                 if log.stat().st_size]
        return ("\n" + "\n".join(tails)) if tails else ""

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        """Sends one request to the helper and returns its answer. A refused request is a `BookError` naming the op."""
        helper = self.helper
        if helper is None or helper.stdin is None or helper.stdout is None:
            raise BookError("the desktop session is not started")
        helper.stdin.write(json.dumps({"op": op, **fields}) + "\n")
        helper.stdin.flush()
        line = helper.stdout.readline()
        if not line:
            raise BookError("the desktop helper exited" + self.logs())
        answer = json.loads(line)
        if not answer.get("ok"):
            raise (Gone if answer.get("gone") else BookError)(f"the desktop helper could not {op}: {answer.get('error')}")
        return answer

    def stop(self) -> None:
        self.finish()
        self.quit_app()
        helper, self.helper = self.helper, None
        if helper is not None and helper.poll() is None:
            end(helper)
        session, self.session = self.session, None
        if session is not None:
            session.close_secrets()
            session.close()
        if self.root is not None:
            shutil.rmtree(self.root, ignore_errors=True)
            self.root = None
            self.home = None

    def fresh_home(self) -> Path:
        assert self.root is not None
        home = Path(tempfile.mkdtemp(prefix="home-", dir=self.root))
        for folder in ("config", "data", "cache"):
            (home / folder).mkdir()
        return home

    def filled(self, text: str) -> str:
        assert self.home is not None
        return text.replace("{home}", str(self.home))

    def launch(self) -> None:
        """Starts the app in the session, waits until its window shows a tree, and gives the window input focus."""
        self.lists.forget_picks()
        if self.home is None:
            self.home = self.fresh_home()
        session = self.opened_session()
        if self.keyring:
            session.open_secrets(self.home)
        argv = [self.filled(part) for part in self.command]
        if not Path(argv[0]).exists() and shutil.which(argv[0]) is None:
            raise BookError(f"the app to launch, {argv[0]}, is not built")
        env = {**session.env, **session.folders(self.home), **{name: self.filled(value) for name, value in self.env.items()}}
        self.app = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=self.log("app"), stderr=subprocess.STDOUT, **alone())
        self.ask("attach", pid=self.app.pid)
        self.until(lambda: self.ask("window", focus=True).get("window"), "the app opened no window")
        self.until(self.nodes, "the app's window shows no accessibility tree")
        self.listen()

    def quit_app(self) -> None:
        self.typed = {}
        self.listening = False
        self.opened_at = None
        self.viewport = None
        app, self.app = self.app, None
        if app is not None:
            end(app)

    def restart(self) -> None:
        """Quits the app and launches it again, keeping what it saved."""
        self.quit_app()
        self.launch()

    def lock(self) -> None:
        """Takes the secret store from the app. A `clear` or a `restart` leaves it taken."""
        self.opened_session().lock_secrets()
        self.locked = True

    def unlock(self) -> None:
        """Gives the store back with everything it held."""
        session = self.opened_session()
        session.close_secrets()
        if self.home is not None:
            session.open_secrets(self.home)
        self.locked = False

    def clear(self) -> None:
        """Quits the app and forgets everything it saved: its folders and its keyring. The next `launch` starts it new."""
        self.lists.forget_picks()
        self.quit_app()
        if self.session is not None and not self.locked:
            self.session.close_secrets()
        self.home = None

    def nodes(self) -> list[Node]:
        return [accessible(raw) for raw in self.ask("tree").get("nodes", [])]

    def plays(self, node: Node, component: Component) -> bool:
        kinds = KINDS.get(ROLES.get(component.kind) or "")
        return kinds is None or node.kind in kinds

    def tap(self, node: Node, held: tuple[str, ...] = ()) -> None:
        """Runs the node's own action, or clicks it when it offers none or a control drawn in its middle would take the action."""
        self.ask("window", focus=True)
        taken = covered(node, self.nodes())
        if not held and isinstance(node, Accessible) and node.actions and not taken(node.centre) and self.ask("act", path=list(node.path), id=node.id).get("acted"):
            return
        self.click(node, held)

    def click(self, node: Node, held: tuple[str, ...] = ()) -> None:
        x, y = place_inside(node.box, covered(node, self.nodes()))
        self.ask("click", x=x, y=y, held=held)

    def press(self, component: Component, within: Component | None = None, held: tuple[str, ...] = ()) -> None:
        self.found_again(lambda: self.tap(self.in_view(component, within), held))

    def found_again(self, reach: Callable[[], None]) -> None:
        """Runs `reach` from a new read of the window each time the node it found left before the request got there."""
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                return reach()
            except Gone:
                if time.monotonic() > deadline:
                    raise

    def drag(self, component: Component, onto: Component, press: str = "") -> None:
        """Holds the button from the middle of one control to the middle of another, and presses a key before letting go."""
        start, end = self.locate(component).centre, self.locate(onto).centre
        left, top, right, bottom = self.view()
        for named, (x, y) in ((component, start), (onto, end)):
            if not holds((left, top, right, bottom), (x, y)):
                raise BookError(f"{named.found_by(self.lang)} is out of view, and a drag needs both ends in the window")
        self.ask("drag", x=start[0], y=start[1], to_x=end[0], to_y=end[1], press=press)

    def press_beside(self, component: Component) -> None:
        """Clicks beside a control, where nothing takes the click when the window has such a place."""
        node, controls = self.locate(component), [each for each in self.nodes() if isinstance(each, Accessible) and each.actions]
        place = place_beside(node.box, self.view(), lambda at: any(holds(each.box, at) for each in controls))
        if place is None:
            raise BookError(f"{component.found_by(self.lang)} leaves no place beside it in the window to click")
        self.ask("click", x=place[0], y=place[1])

    def view(self) -> tuple[int, int, int, int]:
        """The edges of the window, once it is in front."""
        left, top, width, height = self.ask("window", focus=True)["window"]
        return left, top, left + width, top + height

    def picture(self) -> tuple[bytes, float]:
        """The window in front, as a PNG of the display, and how many of its pixels one unit of a box covers."""
        assert self.root is not None
        self.view()
        png = self.still(self.root / "still.png")
        return png, int.from_bytes(png[16:20]) / self.display().size()[0]

    def strike(self, combo: str) -> None:
        """Presses a key, with the ones held before it, on what holds the focus."""
        self.ask("window", focus=True)
        self.ask("keys", combo=combo)

    def opened(self, component: Component, node: Node) -> list[Node]:
        """The entries a list box already shows, top to bottom, or else the list a tap on a select opens."""
        return self.held(node) or super().opened(component, node)

    def held(self, node: Node) -> list[Node]:
        if not isinstance(node, Accessible) or node.role not in STANDING_LISTS:
            return []
        below = [n for n in self.nodes() if isinstance(n, Accessible) and len(n.path) > len(node.path) and n.path[:len(node.path)] == node.path
                 and n.role in KINDS["option"] and n.shown]
        return sorted(below, key=lambda n: (n.box[1], n.box[0]))

    def close(self, node: Node) -> None:
        if not self.held(node):
            self.back()

    def paste(self, component: Component, value: str) -> None:
        """Puts `value` on the session's clipboard and pastes it into a field, where the field's caret stands."""
        self.opened_session().copy(value)
        self.focus_on(component)
        self.ask("keys", combo="super+v" if sys.platform == "darwin" else "ctrl+v")

    def focus_on(self, component: Component, within: Component | None = None) -> None:
        self.found_again(lambda: self.give_focus(self.locate(component, within)))
        self.until(lambda: "focused" in self.states(component, within), f"{component.found_by(self.lang)} did not take the focus")

    def give_focus(self, node: Node) -> None:
        self.ask("window", focus=True)
        if not (isinstance(node, Accessible) and self.ask("focus", path=list(node.path), id=node.id).get("focused")):
            self.click(node)

    def type_into(self, component: Component, value: str, within: Component | None = None) -> None:
        self.focus_on(component, within)
        self.ask("keys", combo="ctrl+a")
        self.ask("keys", combo="BackSpace")
        self.ask("type", text=value)
        if not self.secret(component, within):
            self.settle(component, value, within)

    def settle(self, component: Component, value: str, within: Component | None) -> None:
        """Waits until the app has taken every typed key, which shows as the field holding `value`. A field that keeps
        less, such as one with a length limit, is left for the caller to judge once the driver's limit passes."""
        deadline = time.monotonic() + self.timeout
        while self.value(component, within) != value and time.monotonic() < deadline:
            continue

    def states(self, component: Component, within: Component | None = None) -> frozenset[str]:
        found = self.find(component, within)
        return found.states if isinstance(found, Accessible) else frozenset()

    def unread(self, component: Component, within: Component | None = None) -> frozenset[str]:
        found = self.find(component, within)
        return found.unread if isinstance(found, Accessible) else frozenset()

    def secret(self, component: Component, within: Component | None) -> bool:
        found = self.locate(component, within)
        return isinstance(found, Accessible) and found.role in SECRET_ROLES

    def value(self, component: Component, within: Component | None = None) -> str:
        if self.secret(component, within):
            return self.typed.get(component.found_by(self.lang), "")
        return super().value(component, within)

    def fill(self, component: Component, value: str, within: Component | None = None) -> None:
        """Types `value` into a field, or picks it in a select. A secret field cannot be read back, so its value is
        the text last typed into it."""
        if component.kind != "select" and self.secret(component, within):
            self.type_into(component, value, within)
            self.typed[component.found_by(self.lang)] = value
            self.hidden.add(value)
            return
        super().fill(component, value, within)

    def back(self) -> None:
        self.ask("window", focus=True)
        self.ask("keys", combo="Escape")

