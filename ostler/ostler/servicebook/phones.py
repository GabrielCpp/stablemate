"""Plays a book's screens in an app on an Android phone. The stack says which app it is and at which ports of the phone's
host it looks for its services. The play stands at those ports, passes each request on to the stack, and holds the app
to what it asked and what it was answered."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ostler.book.framed import Head, Message
from ostler.book.nodes import Node
from ostler.book.proxy import Proxy, Recording
from ostler.book.screen import Component
from ostler.qa import android, phones as qa_phones
from ostler.servicebook import signing, words
from ostler.servicebook.apps import Apps, component
from ostler.servicebook.around import AroundPhone
from ostler.servicebook.asking import layered
from ostler.servicebook.calls import Lost
from ostler.servicebook.framing import frame_of, named
from ostler.servicebook.gestures import Back, Outside, Pull, Upload
from ostler.servicebook.judging import Account
from ostler.servicebook.keys import Press
from ostler.servicebook.layout import laid_under
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.naming import closest, fixed
from ostler.servicebook.pages import Open
from ostler.servicebook.photos import pick_photo
from ostler.servicebook.play import Player
from ostler.servicebook.scrolling import Phone
from ostler.servicebook.seen import Act, Seen
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.values import View

ROLE_OF = {"EditText": "textbox", "Button": "button", "ImageButton": "button", "CheckBox": "checkbox", "Switch": "switch", "RadioButton": "radio"}
CONTROLS = frozenset(ROLE_OF.values())
TICKED = frozenset({"checkbox", "switch", "radio"})
PAGES = ("text/html", "text/css", "image/")
DRAWN_FOR, CALLED, ICON = "sec-fetch-dest", "empty", "/favicon.ico"
UNTOLD = frozenset({"focused", "expanded", "checked", "pressed", "selected", "busy"})


@dataclass(frozen=True)
class Asked:
    """A request the app made, as the address it reached would see it."""

    method: str
    url: str
    headers: dict[str, str]
    post_data: str | None


@dataclass(frozen=True)
class Answered:
    request: Asked
    status: int
    headers: Mapping[str, str]
    body: bytes

    @property
    def url(self) -> str:
        return self.request.url

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def all_headers(self) -> dict[str, str]:
        """The headers a browser would hide from a page too, such as the one that sets a cookie."""
        return {**self.headers}


def _named(head: Head) -> dict[str, str]:
    return {name.lower(): value for name, value in head.headers}


class Overheard(Recording):
    """Hands on each request that crosses one port, with its answer or as lost."""

    def __init__(self, base: str, hear: Callable[[Answered | Lost, str], None]) -> None:
        super().__init__()
        self.base, self.hear = base, hear

    def add(self, answer: Message) -> None:
        super().add(answer)
        if answer.request is not None:
            status = answer.head.first.split()[1:2]
            self.hear(Answered(self._asked(answer.request), int(status[0]) if status else 0, _named(answer.head), answer.body),
                      answer.head.header("content-type"))

    def lose(self, request: Message) -> None:
        self.hear(Lost(self._asked(request)), "")

    def _asked(self, request: Message) -> Asked:
        method, target = request.asked
        return Asked(method, f"{self.base}{target}", _named(request.head),
                     request.body.decode("utf-8", "replace") if request.body else None)


def seen_of(nodes: list[Node], parts: list[words.Part]) -> list[Seen]:
    """The phone's screen in a book's role words. Android names the class of a control and says of no text what it is, so
    a text carries the role the book gives it, a control's only when nothing else has that name or it is the control's
    whole name. A filled field goes by its label, the last of its names, and holds what was typed. Of the states a person sees
    on a control it tells whether it is disabled and whether a box is ticked."""
    seen, roles = [], {part.called: part.role for part in sorted(reversed(parts), key=lambda part: part.role not in CONTROLS) if part.called}
    plain = [called for called, role in roles.items() if role not in CONTROLS or fixed(called) == len(called)]
    for node in nodes:
        for name in node.names[:1]:
            role = ROLE_OF.get(node.kind) or roles.get(closest(name, plain) or closest(name, roles) or "", "text")
            states = frozenset[str]() if node.enabled else frozenset({"disabled"})
            told = frozenset({"checked"}) if role in TICKED and node.checked is not None else frozenset[str]()
            label = node.names[-1] if role == "textbox" else name
            seen.append(Seen(role, label, value=name if label != name else "", states=states | (told if node.checked else frozenset()),
                             unread=UNTOLD - told, box=node.box))
    return seen


@dataclass(frozen=True)
class Line:
    """The phone's network, cut and mended at every port the app calls."""

    proxies: list[Proxy]

    def set_offline(self, off: bool) -> None:
        for proxy in self.proxies:
            proxy.unplug(off)


class Phones(Apps):
    surrounds = AroundPhone

    def __init__(self, player: Player, book: Book, app: words.Entry) -> None:
        super().__init__(player, book, app)
        self.device: Phone | None = None
        self.proxies: list[Proxy] = []
        self.listens: dict[int, str] = {}
        self.holder: words.Actor | None = None
        self.heard = 0
        self.over: list[words.Part] = []

    def _started(self) -> Phone:
        told = self.launched("app")
        for of in self.book.of(words.Screen):
            for door in signing.doors(self.player, of):
                asked = [each.on for each in signing.way_in(self.player, door, of) if each.on is not None]
                self.parts += [part for each in asked for part in each.parts().values() if part not in self.parts]
        device = Phone(str(told["app"]))
        emulator = str(told.get("emulator") or "").strip()
        if emulator and not android.ready(device.serial):
            spec = qa_phones.PhoneSpec(
                app_id=str(told["app"]),
                platforms={"android": qa_phones.PlatformApp(app=str(told.get("apk") or ""), virtual=emulator)},
            )
            device.serial = qa_phones.boot(spec, qa_phones.Tools()).id
        device.start()
        device.welcome_browser()
        self.device = device
        if told.get("apk"):
            apk = Path(str(told["apk"]))
            if not apk.is_file():
                raise BookError(f"{self.player.stack.file}: {self.app.address} names the package {apk}, which is no file")
            device.adb("install", "-r", "-g", str(apk), timeout=600)
        self.listens = {int(port): str(address) for port, address in (told.get("listens") or {}).items()}
        self._listen()
        return device

    def _listen(self) -> None:
        """Hears the app on each port it calls. A stack started again answers elsewhere, and the app is sent there."""
        for port, address in self.listens.items():
            base = self.player.stack.at(address)
            place = urlsplit(base)
            target = (str(place.hostname), int(place.port or 80))
            held = next((each for each in self.proxies if each.port == port), None)
            if held is None or held.target != target:
                if held is not None:
                    held.stop()
                    self.proxies.remove(held)
                self.proxies.append(Proxy(port, target, Overheard(base, self.hear)).start())
                self.proxies[-1].unplug(self.player.entries.offline)
                if self.device is not None:
                    self.device.adb("reverse", f"tcp:{port}", f"tcp:{port}")

    def hear(self, answer: Answered | Lost, content: str) -> None:
        """Keeps an answer the app got. What the phone's browser loads to draw a page is no call of the app."""
        window = self.open_for.get(0)
        if window is None:
            return
        self.heard += 1
        window.answers.append(answer)
        made = (answer.request.method, answer.url.split("?")[0])
        moved = isinstance(answer, Answered) and 300 <= answer.status < 400
        drawn = answer.request.headers.get(DRAWN_FOR, CALLED) != CALLED or urlsplit(answer.url).path == ICON
        if not moved and not drawn and not content.startswith(PAGES) and made not in window.asked:
            window.asked.append(made)

    def close(self) -> None:
        for proxy in self.proxies:
            proxy.stop()
        if self.device is not None:
            self.device.clear()
            self.device.stop()

    def window(self, account: Account | None) -> Open:
        """The phone in this person's hands. One person's phone keeps nothing of the last one's."""
        window = super().window(account)
        window.context = Line(self.proxies)
        self._listen()
        actor = account.actor if account else None
        if actor is not self.holder:
            self.clear()
            self.holder = actor
        return window

    def clear(self) -> None:
        window = super().window(None)
        window.page.clear()
        window.answers.clear()

    def restart(self) -> None:
        super().window(None).page.restart()

    def leave(self, *, back: bool) -> None:
        """Goes to the phone's home screen, or comes back to the app where it was left."""
        page = super().window(None).page
        page.launch() if back else page.leave()

    def stranger(self, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> View:
        self.clear()
        return super().stranger(of, sends)

    @staticmethod
    def fit(window: Open, viewport: Viewport | None) -> None:
        if viewport is not None:
            raise BookError(f"a phone plays at its own size, and the book states the viewport {viewport.name}")

    def go(self, window: Open, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> None:
        """Opens the app from the phone's home screen. Who is signed in stays signed in, as on a person's own phone."""
        self.over = []
        window.answers.clear()
        window.page.restart()
        self.stay(window, of)

    def press(self, window: Open, of: type[words.Interaction], each: Act, sends: Mapping[str, Any]) -> None:
        if isinstance(each, Back):
            window.page.back()
        elif isinstance(each, Pull):
            window.page.pull()
        elif isinstance(each, Outside):
            window.page.press_beside(component(named(each.part, sends.get("email"), sends)))
        elif isinstance(each, Press):
            if each.held:
                raise BookError(f"{of.__name__} holds {' and '.join(each.held)} down, and a phone's keyboard holds none")
            window.page.adb("shell", "input", *each.on_phone)
        else:
            raise BookError(f"{of.__name__} acts with {type(each).__name__}, and a phone is tapped and typed into")

    def pick_file(self, window: Open, part: words.Part, sent: Upload, within: Component | None) -> None:
        pick_photo(window.page, component(part), within, sent)

    def snapshot(self, window: Open) -> list[Seen]:
        """The whole page. What lies over another screen is read as it stands, since it may go while a page is scrolled."""
        return seen_of(window.page.nodes(), self.over) if self.over else seen_of(window.page.whole(self.heard), self.parts)

    def judge(self, window: Open, of: type[words.Screen], account: Account, seen: list[Seen] | None = None) -> View:
        if seen is None:
            self.over = self._over(of)
        return super().judge(window, of, account, seen)

    def _over(self, of: type[words.Screen]) -> list[words.Part]:
        """Every part that can be in view while the screen lies over another one, and none for a screen that never does."""
        under = [part for case in self.cases(of) for part in laid_under(case)] if layered(of) else []
        frame = frame_of(of)
        return [*of.parts().values(), *(frame.parts().values() if frame else ()), *under] if under else []

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        super().touch(window, of, sends)
        self.over = []
