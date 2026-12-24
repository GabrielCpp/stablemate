"""Plays a book's screens in a desktop app's window. The app runs in a session of its own, the play acts on the window
through its accessibility tree, and it reads what the window shows and what a screen reader hears of it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.book.desktop import KINDS, Accessible, Desktop
from ostler.book.desktopsession import session_of
from ostler.book.nodes import Node
from ostler.book.phases import ASSERTIVE, POLITE
from ostler.servicebook import words
from ostler.servicebook.apps import Apps, component
from ostler.servicebook.calls import Heard
from ostler.servicebook.gestures import Drag, Holding, Outside
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.framing import named
from ostler.servicebook.naming import goes_by
from ostler.servicebook.pages import Open
from ostler.servicebook.play import Player
from ostler.servicebook.raising import Raised
from ostler.servicebook.seen import Act, Seen, reached
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.values import Mismatch, View

ROLE_OF = {kind: role for role, kinds in KINDS.items() for kind in kinds} | {"label": "text", "static": "text", "status bar": "text", "comment": "note"}
HEARD = {"status": POLITE, "alert": ASSERTIVE}


def seen_of(nodes: list[Node], parts: list[words.Part], *, fields_read: bool = True) -> list[Seen]:
    """The window's tree in a book's role words. A text the screen states as heard carries the role the book gives it. A
    node that takes no input reads disabled, except a text box on a system that tells nothing of whether one does."""
    heard = [part for part in parts if part.role in HEARD]
    seen = []
    for node in nodes:
        name = node.names[0] if node.names else ""
        role = ROLE_OF.get(node.kind, node.kind)
        states, unread = (node.states, node.unread) if isinstance(node, Accessible) else (frozenset(), frozenset())
        path = node.path if isinstance(node, Accessible) else ()
        if role == "textbox" and not fields_read:
            unread = unread | {"disabled"}
        elif not node.enabled:
            states = states | {"disabled"}
        if role == "text":
            role = next((part.role for part in heard if goes_by(part.called or "", name)), role)
        seen.append(Seen(role, name, value=node.text if role == "textbox" else "", states=states, unread=unread, box=node.box,
                         path=path, id=node.id, hint=node.hint if isinstance(node, Accessible) else None))
    return seen


class Window(Desktop):
    """A desktop app's window, where a name that leaves a blank finds what fills it."""

    def called(self, node: Node, name: str) -> bool:
        return any(goes_by(name, each) for each in node.names)

    def printed(self) -> str:
        log = self.root / "app.log" if self.root is not None else None
        return log.read_text(encoding="utf-8", errors="replace") if log is not None and log.is_file() else ""

    def wrote(self) -> str:
        """What every file holds that the app kept in a home of the play, through every start as new."""
        files = [each for home in (self.root.glob("home-*") if self.root is not None else ()) for each in home.rglob("*")]
        return "\n".join(each.read_text(encoding="utf-8", errors="replace") for each in files if each.is_file() and not each.is_symlink())


class Windows(Apps):
    def __init__(self, player: Player, book: Book, app: words.Entry) -> None:
        super().__init__(player, book, app)
        self.desktop: Window | None = None
        self.opening = False
        self.again = self.raised = Raised(HEARD)

    def window(self, account: Account | None) -> Open:
        self.player.stack.folders.home = lambda: self.desktop.home if self.desktop else None
        return super().window(account)

    def _started(self) -> Window:
        told = self.launched("command")
        desktop = Window(tuple(str(each) for each in told["command"]),
                          {name: str(value) for name, value in (told.get("environment") or {}).items()},
                          keyring=bool(told.get("keyring")), secrets=str(told.get("secrets") or ""))
        heard = [component(part, HEARD[part.role]) for part in self.parts if part.role in HEARD and part.called]
        desktop.announcements.stated = {each.found_by(""): each for each in heard}
        desktop.start()
        self.desktop = desktop
        return desktop

    def close(self) -> None:
        if self.desktop is not None:
            self.desktop.stop()

    def printed(self) -> str:
        """What the app wrote on its output since the play opened it, through every restart."""
        return self.desktop.printed() if self.desktop is not None else ""

    def wrote(self) -> str:
        return self.desktop.wrote() if self.desktop is not None else ""

    def hidden(self) -> set[str]:
        """Every text the play typed into a field that hides it."""
        return self.desktop.hidden if self.desktop is not None else set()

    def restart(self) -> None:
        self.window(None).page.restart()
        self.opening = True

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
        self.opening, self.raised.parts = False, ()
        answer = super().after(window, of, account, heard)
        again, self.raised.parts = self.raised.parts, None
        self.heard(window, of, account.actor, again)
        return answer

    def read(self, window: Open, of: type[words.Screen], actor: words.Actor) -> View:
        """Reads a screen. What stands on the screen the app opens at is where a screen reader starts, so none of it is news."""
        answer = super().read(window, of, actor)
        if self.opening:
            self.opening = False
            window.page.listen()
        else:
            self.heard(window, of, actor)
        return answer

    def press(self, window: Open, of: type[words.Interaction], each: Act, sends: Mapping[str, Any]) -> None:
        if isinstance(each, Press):
            window.page.strike(each.on_desktop)
            return
        parts = [component(named(one, sends.get("email"), sends)) for one in reached(each)]
        if isinstance(each, Drag):
            window.page.drag(*parts, press="" if each.press is None else each.press.on_desktop)
        elif isinstance(each, Holding):
            window.page.press(*parts, self.standing_in(each.part, sends), each.on_desktop)
        elif isinstance(each, Outside):
            window.page.press_beside(*parts)
        elif not isinstance(each, Paste):
            raise BookError(f"{of.__name__} uses {type(each).__name__}, which a desktop window does not take")
        elif each.html:
            raise BookError(f"{of.__name__} pastes html, and a desktop play pastes plain text only")
        else:
            window.page.paste(*parts, str(sends[each.part.name]))

    def heard(self, window: Open, of: Any, actor: words.Actor, again: tuple[words.Part, ...] = ()) -> None:
        faults = window.page.announcement_faults([component(part, HEARD[part.role]).found_by("") for part in again])
        if faults:
            raise Failed(of.__name__, f"as {actor.role}", Mismatch("is heard once, at the urgency the book states",
                                                                     "; ".join(faults)), str(of.source))

    def snapshot(self, window: Open) -> list[Seen]:
        return seen_of(window.page.nodes(), self.parts, fields_read=session_of().reads_disabled_fields)
