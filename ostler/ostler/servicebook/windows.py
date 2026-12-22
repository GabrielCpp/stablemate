"""Plays a book's screens in a desktop app's window. The app runs in a session of its own, the play acts on the window
through its accessibility tree, and it reads what the window shows and what a screen reader hears of it."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator, Mapping
from typing import Any

from ostler.book.desktop import KINDS, Accessible, Desktop
from ostler.book.desktopsession import session_of
from ostler.book.labels import as_label
from ostler.book.nodes import Node
from ostler.book.phases import ASSERTIVE, POLITE
from ostler.book.roles import ROLES
from ostler.book.screen import Component
from ostler.servicebook import words
from ostler.servicebook.acting import PICKED, TYPED
from ostler.servicebook.calls import Heard
from ostler.servicebook.clipboard import OfDesktop
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.layout import InWindow
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.framing import named
from ostler.servicebook.naming import goes_by
from ostler.servicebook.outcomes import acts
from ostler.servicebook.pages import TOLD_ROLES, Open, Pages
from ostler.servicebook.play import Player
from ostler.servicebook.seen import Seen
from ostler.servicebook.waiting import patiently
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.values import Mismatch, View

BUILD_SECONDS = 1800
ROLE_OF = {kind: role for role, kinds in KINDS.items() for kind in kinds} | {"label": "text", "static": "text", "status bar": "text"}
KIND_OF = {role: kind for kind, role in reversed(ROLES.items())}
HEARD = {"status": POLITE, "alert": ASSERTIVE}


def surfaces(player: Player, book: Book) -> Pages:
    """The player of the book's screens: a desktop app's window when the book has a desktop entry, else a browser."""
    app = next((entry for entry in book.service.entries if entry.kind == "desktop"), None)
    return Pages(player) if app is None else Windows(player, book, app)


def component(part: words.Part, announced: str = "") -> Component:
    return Component(None, KIND_OF.get(part.role, part.role), as_label(part.called), announced=announced)


def seen_of(nodes: list[Node], parts: list[words.Part], *, fields_read: bool = True) -> list[Seen]:
    """The window's tree in a book's role words. A text the screen states as heard carries the role the book gives it. A
    node that takes no input reads disabled, except a text box on a system that tells nothing of whether one does."""
    heard = [part for part in parts if part.role in HEARD]
    seen = []
    for node in nodes:
        name = node.names[0] if node.names else ""
        role = ROLE_OF.get(node.kind, node.kind)
        states, unread = (node.states, node.unread) if isinstance(node, Accessible) else (frozenset(), frozenset())
        if role == "textbox" and not fields_read:
            unread = unread | {"disabled"}
        elif not node.enabled:
            states = states | {"disabled"}
        if role == "text":
            role = next((part.role for part in heard if goes_by(part.called or "", name)), role)
        seen.append(Seen(role, name, states=states, unread=unread, box=node.box))
    return seen


def built(name: str, command: list[str]) -> None:
    """Builds a desktop app to its end, so the wait for its window counts only the app's own start."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=BUILD_SECONDS, check=False)
    except subprocess.TimeoutExpired as late:
        raise BookError(f"{name} did not build within {BUILD_SECONDS} seconds") from late
    if done.returncode:
        raise BookError(f"{name} did not build, exit {done.returncode}:\n{(done.stderr or done.stdout).strip()[-2000:]}")


class Window(Desktop):
    """A desktop app's window, where a name that leaves a blank finds what fills it."""

    def called(self, node: Node, name: str) -> bool:
        return any(goes_by(name, each) for each in node.names)


class Windows(Pages):
    told_roles, places = TOLD_ROLES | {"text", "checkbox"}, InWindow()

    def __init__(self, player: Player, book: Book, app: words.Entry) -> None:
        super().__init__(player)
        self.clipboard = OfDesktop()
        self.book, self.app = book, app
        self.parts = [part for kind in (words.Frame, words.Screen) for of in book.of(kind) for part in of.parts().values()]
        self.desktop: Desktop | None = None
        self.opening = False
        player.stack.folders.home = lambda: self.desktop.home if self.desktop else None

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return patiently(seconds)

    def window(self, account: Account | None) -> Open:
        if 0 not in self.open_for:
            self.desktop = self._started()
            self.open_for[0] = Open(None, self.desktop)
        return self.open_for[0]

    def _started(self) -> Desktop:
        stack = self.player.stack
        told = stack.launch(stack.behind(self.app.address).name)
        if not told.get("command"):
            raise BookError(f"{stack.file}: {self.app.address} gives no command to launch")
        if told.get("build"):
            built(str(self.app.address), [str(each) for each in told["build"]])
        desktop = Window(tuple(str(each) for each in told["command"]),
                          {name: str(value) for name, value in (told.get("environment") or {}).items()},
                          keyring=bool(told.get("keyring")), secrets=str(told.get("secrets") or ""))
        heard = [component(part, HEARD[part.role]) for part in self.parts if part.role in HEARD and part.called]
        desktop.announcements.stated = {each.found_by(""): each for each in heard}
        desktop.start()
        return desktop

    def close(self) -> None:
        if self.desktop is not None:
            self.desktop.stop()

    def restart(self) -> None:
        self.window(None).page.restart()
        self.opening = True

    def clear(self) -> None:
        self.window(None).page.clear()

    @staticmethod
    def fit(window: Open, viewport: Viewport | None) -> None:
        """Gives the window the viewport's size, or the size the app opened it at for None, launching the app first."""
        if window.page.app is None:
            window.page.launch()
        window.page.resize(viewport)

    def go(self, window: Open, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> None:
        """Opens the app as it starts: anything it saved is forgotten and it is launched again."""
        window.page.clear()
        window.page.launch()
        self.opening = True
        self.stay(window, of)

    def after(self, window: Open, of: type[words.Interaction], account: Account, heard: Heard) -> View:
        self.opening = False
        answer = super().after(window, of, account, heard)
        self.heard(window, of, account.actor)
        return answer

    def stands_at(self, window: Open, of: type[words.Screen]) -> None:
        """A window has no address, so what it shows says which screen it is."""

    def read(self, window: Open, of: type[words.Screen], actor: words.Actor) -> View:
        """Reads a screen. What stands on the screen the app opens at is where a screen reader starts, so none of it is news."""
        answer = super().read(window, of, actor)
        if self.opening:
            self.opening = False
            window.page.listen()
        else:
            self.heard(window, of, actor)
        return answer

    def heard(self, window: Open, of: Any, actor: words.Actor) -> None:
        faults = window.page.announcement_faults()
        if faults:
            raise Failed(of.__name__, f"as {actor.role}", Mismatch("is heard once, at the urgency the book states",
                                                                     "; ".join(faults)), str(of.source))

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        self.fit(window, of.viewport)
        for each in acts(of):
            if isinstance(each, Press):
                window.page.strike(each.on_desktop)
                continue
            part = named(each.part if isinstance(each, Paste) else each, sends.get("email"), sends)
            if isinstance(each, Paste):
                if each.html:
                    raise BookError(f"{of.__name__} pastes html, and a desktop play pastes plain text only")
                window.page.paste(component(part), str(sends[part.name]))
            elif part.role in TYPED or part.role == PICKED and part.name in sends:
                window.page.fill(component(part), str(sends[part.name]))
            else:
                window.page.press(component(part))

    def snapshot(self, window: Open) -> list[Seen]:
        return seen_of(window.page.nodes(), self.parts, fields_read=session_of().reads_disabled_fields)
