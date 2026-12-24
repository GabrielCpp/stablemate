"""What a page asked the services behind it, read back from the browser and held against each call's own book."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

from ostler.servicebook import asking, signing, words
from ostler.servicebook.browsing import Lost
from ostler.servicebook.case_parts import Row
from ostler.servicebook.cases import INTERFACES, Key
from ostler.servicebook.effects import UNREACHABLE
from ostler.servicebook.forwarding import arrived
from ostler.servicebook.framing import frame_of
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.outcomes import REPLY
from ostler.servicebook.play import Player
from ostler.servicebook.seen import Seen
from ostler.servicebook.skipping import goes_without, tells
from ostler.servicebook.states import From, GoesTo, declared
from ostler.servicebook.values import PLACE, Mismatch, View
from ostler.servicebook.wire import Said, route_matches


BODILESS = (204, 205, 304)

NO_CHUNKS = len(b"0\r\n\r\n")


class NotThere(Mismatch):
    """What an action itself did not do: ask a call, or open the screen it leads to."""


def named_in(seen: list[Seen]) -> set[tuple[str, str]]:
    return {(each.role, each.name) for each in seen}


def rests_at(of: type[words.Screen], at: str, library: Any) -> bool:
    """Whether a page at this address is the screen. An app may carry a screen on to an address below its own, which
    is still that screen as long as no other screen of the book opens there."""
    path = urlsplit(of.path).path
    if route_matches(f"GET {path}", "GET", at):
        return True
    top = "/".join(at.split("/")[:path.count("/") + 1])
    if path == "/" or not route_matches(f"GET {path}", "GET", top):
        return False
    return not any(route_matches(f"GET {urlsplit(each.path).path}", "GET", at) for each in library.home(of).of(words.Screen))


@dataclass
class Heard:
    """What the calls of an action answered so far: the view of them together, their raw fields, and what each one was."""

    since: int
    stood: set[tuple[str, str]] = field(default_factory=set)
    view: View = field(default_factory=lambda: View(None, ""))
    raw: dict[str, Any] = field(default_factory=dict)
    cases: dict[int, View] = field(default_factory=dict)
    skipped: list[Any] = field(default_factory=list)

    def may_move_on(self, rows: list[Row], seen: list[Seen]) -> bool:
        """Whether the page is as it was before the action, while a case the action leaves goes to another screen."""
        return any(isinstance(each.out[0], GoesTo) for each in rows) and named_in(seen) == self.stood

    def add(self, of: Any, view: View, body: Any) -> None:
        self.cases[id(of)] = view
        self.view.__dict__.update({k: v for k, v in view.__dict__.items() if k not in ("made", "met", "cells", "seen")})
        self.view.met, self.view.cells = {**self.view.met, **view.met}, {**self.view.cells, **view.cells}
        self.raw.update(body if isinstance(body, dict) else {})


class Calls:
    def __init__(self, player: Player) -> None:
        self.player = player
        self.unstated: list[tuple[Book, tuple[Any, str, str]]] = []

    @property
    def library(self) -> Library:
        return self.player.library

    def reads(self, of: Any) -> list[Any]:
        """The calls a screen or an interaction makes itself."""
        sent = getattr(of, "sends", None) if issubclass(of, words.Interaction) else None
        named = [self.library.asked(each) if isinstance(each, words.Call) else self.library.find(each.element) if isinstance(each, From) else each
                 for each in (*getattr(of, "reads", ()), *([] if sent is None or isinstance(sent, From) else [sent]))]
        made = [read for each in named for read in ([each] if issubclass(each, INTERFACES) else self.player.judge.outcomes.asks(each))]
        return made + (self.player.judge.outcomes.asks(of) if asking.layered(of) else [])

    def around(self, of: Any) -> list[Any]:
        """The calls the shell around a screen makes itself, whichever screen it stands around."""
        screen = of.on if issubclass(of, words.Interaction) else of
        frame = frame_of(screen) if isinstance(screen, type) and issubclass(screen, words.Screen) else None
        return self.reads(frame) if frame else []

    def address(self, of: Any) -> str:
        return self.player.stack.at(self.library.home(of).entry(of).address)

    def reached(self, read: Any, method: str, url: str) -> str | None:
        """The path a request reached a call by, through the gateway it was made to, or None for another call."""
        address, path = arrived(self.player.stack, url)
        if address != self.address(read) or not route_matches(read.route, method, path):
            return None
        blanks = len(PLACE.findall(read.route))
        closer = (each for each in self.library.home(read).of(words.Endpoint) if len(PLACE.findall(each.route)) < blanks)
        return None if any(route_matches(each.route, method, path) for each in closer) else path

    def newest(self, answers: list[Any], of: type[words.Screen], account: Account) -> Heard:
        """The newest answer of each call the screen makes, held against that call's own book. Opening a screen changes
        nothing, so a call that writes is due from the act that makes it and is read here only when it was made.
        A call only some cases need is due when the other answers leave no case that goes without it, and a call the
        journey keeps waiting was asked."""
        told = Heard(0)
        for read in self.reads(of):
            if self.library.home(read).vendor:
                continue
            if (held := self._latest(answers, of, read, account)) is not None:
                told.add(read, *held)
            elif not self._writes(read) and not self.player.entries.holding.caught(read):
                told.skipped.append(read)
        if told.skipped and (due := self._due(of, told, account)) is not None:
            raise Mismatch(f"asks {due.__name__}", "never asked it")
        return told

    def shell(self, answers: list[Any], of: type[words.Screen], account: Account) -> dict[Key, frozenset[str]]:
        """The case of each call the frame around a screen makes itself, by its newest answer, held against that call's own book."""
        met = dict[Key, frozenset[str]]()
        for read in self.around(of):
            if not self.library.home(read).vendor and (held := self._latest(answers, frame_of(of), read, account)) is not None:
                met.update(held[0].met)
        return met

    def _due(self, of: Any, told: Heard, account: Account) -> Any:
        """The first call the page should have made, or None when a case the answers leave goes without all it skipped."""
        for read in told.skipped:
            if self._tells(of, read):
                spared = bool(self.without(of, told, account, [read]))
            else:
                makers = self._makers(of, read)
                spared = bool(makers) and all(self._tells(each, read) and self.without(each, told, account, [read]) for each in makers)
            if not spared:
                return read
        return None if self.without(of, told, account) else told.skipped[0]

    def _tells(self, of: Any, read: Any) -> bool:
        """Whether the cases of an element tell this call's answers apart."""
        return asking.layered(of) and tells(self.player.judge.outcomes, of, self._keys(of, [read]))

    def _makers(self, of: Any, read: Any) -> list[Any]:
        """The actions below an element that make this call. One of them may go without it where the element shows nothing of it."""
        named = [each for each in getattr(of, "reads", ()) if isinstance(each, type) and issubclass(each, words.Action)]
        return [owner for each in (of, *named) for owner, _, below in self._links(each) if below is read and owner is not of]

    def without(self, of: Any, told: Heard, account: Account, skipped: list[Any] | None = None) -> list[Row]:
        """The cases a screen may show with the calls it skipped still unanswered."""
        keys = self._keys(of, told.skipped if skipped is None else skipped)
        return goes_without(self.player.judge.outcomes, of, self.player.asked(of, account, {}), told.view.met, keys)

    def _keys(self, of: Any, reads: list[Any]) -> set[Key]:
        """The values the cases of an element take from these calls."""
        return {key for owner, link, below in self._links(of) if below in reads for key in self._told_by(owner, link, below)}

    def _told_by(self, owner: Any, link: From, below: Any) -> set[Key]:
        return {(owner.__name__, link.name)} if link.collapse else {*self.player.judge.outcomes.reader.groups(below)}

    def _latest(self, answers: list[Any], of: Any, read: Any, account: Account) -> tuple[View, Any] | None:
        """The newest answer of one call, held against its own book, or None for a call that was not made."""
        for response in reversed(answers):
            if self._told(of, read, response) and (path := self.reached(read, response.request.method, response.url)) is not None:
                return self._held(read, response, path, account)
        return None

    def _writes(self, of: Any) -> bool:
        return not of.route.upper().startswith(("GET ", "HEAD ")) and bool(self.player.judge.outcomes.reader.writes(of))

    def follow(self, answers: list[Any], of: Any, heard: Heard, account: Account) -> None:
        """Holds each answer that came since the action began, once, so the records it changed are known from here on."""
        while heard.since < len(answers):
            response = answers[heard.since]
            heard.since += 1
            for asked in self.reads(of):
                path = None if self.library.home(asked).vendor or not self._told(of, asked, response) else self.reached(asked, response.request.method, response.url)
                if path is None:
                    continue
                heard.add(asked, *self._judged(asked, response, path, account, f"asked by {of.__name__}"))
                break

    def judged(self, of: Any, response: Any, account: Account, when: str) -> View:
        """Holds one answer against its call's own book, so the records it changed are known from here on."""
        path = self.reached(of, response.request.method, response.url)
        assert path is not None
        return self._judged(of, response, path, account, when)[0]

    def _judged(self, of: Any, response: Any, path: str, account: Account, when: str) -> tuple[View, Any]:
        try:
            return self._held(of, response, path, account)
        except Mismatch as mismatch:
            raise Failed(of.__name__, when, mismatch, str(of.source)) from None

    def rows(self, of: Any, heard: Heard, account: Account) -> list[Row]:
        """The cases of an action that its calls' answers leave."""
        return self.player.judge.outcomes.meant(of, self.player.asked(of, account, {}), heard.view.met)

    def unasked(self, of: Any, row: Row, heard: Heard) -> Any:
        """A call that this case tells apart by its answer and that the page never made."""
        groups = self.player.judge.outcomes.reader.groups(of)
        told = {key for key, group, values in zip(groups, groups.values(), row.values, strict=True) if values != {*group.names}}
        for owner, link, below in self._links(of):
            if id(below) in heard.cases or self.library.home(below).vendor:
                continue
            if told & self._told_by(owner, link, below):
                return below
        return None

    def settle(self, windows: list[Any]) -> None:
        """Judges what the windows asked so far. A stack started again answers elsewhere, and an old address tells no call."""
        for window in windows:
            for book in {id(home): home for home in map(self.library.home, window.used)}.values():
                self.unstated += [(book, each) for each in self.undeclared(window.asked, window.used, book)]
            window.asked.clear()

    def undeclared(self, asked: list[tuple[str, str]], used: list[Any], book: Book) -> Iterator[tuple[Any, str, str]]:
        """Each request a page made that nothing it showed or did states."""
        mine = [each for each in used if self.library.home(each) is book]
        known = [read for of in mine for read in (*self.reads(of), *self.around(of))]
        for door, of in ((door, of) for of in mine if issubclass(of, words.Screen) for door in signing.doors(self.player, of)):
            known += [*self.library.home(door).of(words.Endpoint),
                      *(read for act in signing.way_in(self.player, door, of) for read in self.reads(act))]
        for method, url in asked if mine else []:
            if not any(self.reached(read, method, url) is not None for read in known):
                yield mine[-1], method, "".join(arrived(self.player.stack, url))

    def _links(self, of: Any) -> Iterator[tuple[Any, From, Any]]:
        for each in declared(of).values():
            if isinstance(each, From) and not each.state:
                below = self.library.find(each.element)
                if issubclass(below, words.Endpoint):
                    yield of, each, below
                elif not issubclass(below, words.Operation):
                    yield from self._links(below)

    def _told(self, of: Any, read: Any, answer: Any) -> bool:
        """Whether the book says what follows: always for an answer, and for a lost call only where the caller names `Unreachable`."""
        links = [*((link, below) for _, link, below in self._links(of)), *((each, self.library.find(each.element)) for each in asking.unshown(of))]
        return not isinstance(answer, Lost) or any(below is read and UNREACHABLE in link.lost.failures for link, below in links)

    def _held(self, of: Any, response: Any, path: str, account: Account) -> tuple[View, Any]:
        if isinstance(response, Lost):
            lost = View(None, "")
            lost.met = {(of.__name__, REPLY): frozenset({UNREACHABLE})}
            return lost, None
        text = self._text(of, response)
        body = json.loads(text) if text.startswith(("{", "[")) else None
        if asking.layered(of):
            account = replace(account, proof=response.request.headers.get(asking.proof_key(of).lower()))
        asked = self.player.asked(of, account, self._sent(of, response, path) if asking.layered(of) else {})
        return self.player.judge.hold(of, asked, Said(response.status, text, body, beside=response.all_headers()), overheard=True), body

    @staticmethod
    def _sent(of: Any, response: Any, path: str) -> dict[str, Any]:
        """The values a request carried, by the names the call's book gives them."""
        request, template = response.request, of.route.split(" ", 1)[1].split("?")[0]
        sent: dict[str, Any] = {
            name: unquote(value) for piece, value in zip(template.split("/"), path.split("/"), strict=True)
            for name in PLACE.findall(piece)}
        sent |= dict(parse_qsl(urlsplit(request.url).query, keep_blank_values=True))
        fields = asking.fields(of)
        sent = {name: int(value) if name in fields and fields[name].type is int and value.lstrip("-").isdigit() else value
                for name, value in sent.items()}
        carried = request.post_data
        if carried and carried.startswith(("{", "[")):
            body = json.loads(carried)
            sent |= body if isinstance(body, dict) and getattr(of, "body", None) is None else {"body": body}
        headers: Mapping[str, str] = request.headers
        return sent | {name: headers[name.lower()] for name in asking.beside(of) if name.lower() in headers}

    @staticmethod
    def _text(read: Any, response: Any) -> str:
        from playwright.sync_api import Error

        if response.request.method == "HEAD" or response.status in BODILESS or response.headers.get("content-length") == "0":
            return ""
        try:
            text = str(response.text())
            size = 0 if text else response.request.sizes()["responseBodySize"]
        except Error as error:
            raise Mismatch(f"asks {read.__name__}", f"its answer was not kept: {error}") from None
        if size <= NO_CHUNKS or "json" in response.headers.get("content-type", ""):
            return text
        return f"a file of {size} bytes"
