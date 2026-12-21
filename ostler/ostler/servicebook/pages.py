"""Opens a book's screens in a browser, acts on them, and reads what they show."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import suppress
from typing import Any
from urllib.parse import urlsplit

from ostler.book.browser import DEFAULT_SIZE
from ostler.servicebook import landing, words
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.asking import layered
from ostler.servicebook.forwarding import arrived
from ostler.servicebook.framing import framed, introduced, named, same_part
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.judging import Account, Failed, NeverShown
from ostler.servicebook.outcomes import parts_of, touched
from ostler.servicebook.play import Player
from ostler.servicebook.seen import Seen, Sight, focused_on, hold_claims, part_shown, read_snapshot
from ostler.servicebook.browsing import Open, browsing
from ostler.servicebook.states import Shows
from ostler.servicebook.values import Asked, Mismatch, View, fill, short
from ostler.servicebook.wire import Said, route_matches

SHOWS_SECONDS = 20
TYPED = ("textbox", "searchbox", "spinbutton")
TOLD_ROLES = {"heading", "table", "columnheader", "alert", "status", "button", "textbox", "link", "paragraph", "dialog"}
CALLING = {"fetch", "xhr", "eventsource", "ping", "websocket"}


class Pages:
    told_roles = TOLD_ROLES

    def __init__(self, player: Player) -> None:
        self.player, self.open_for = player, dict[int, Open]()
        self.driver: Any = None
        self.browser: Any = None
        self.uncompared: set[str] = set()
        self.shown: set[int] = set()
        self.glanced = View(None, "")

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return browsing(window, seconds)

    def close(self) -> None:
        if self.driver is not None:
            self.browser.close()
            self.driver.stop()

    def restart(self) -> None:
        raise BookError("a page entry restarts with the server behind its address, and no browser restarts")

    def clear(self) -> None:
        """Closes every person's browser, so the next step opens one with nothing kept."""
        for window in self.open_for.values():
            window.context.close()
        self.open_for.clear()

    def perform(self, of: Any, actor: words.Actor, sends: Mapping[str, Any]) -> View:
        if issubclass(of, words.Screen):
            return self.show(of, actor, sends)
        account = self.player.account(actor)
        window = self.window(account)
        given = {name: self.player.value(each, of.__module__) for name, each in sends.items()}
        self.touch(window, of, {**account.known(), **given})
        return self.after(window, of, account)

    def after(self, window: Open, of: type[words.Interaction], account: Account) -> View:
        return landing.land(self, window, of, account) if layered(of) else self.read(window, of.leads_to or of.on, account.actor)

    def show(self, of: type[words.Screen], actor: words.Actor, sends: Mapping[str, Any] | None = None) -> View:
        """Opens a screen the way a person does, signing in on the way, and judges what it shows."""
        return self.read(self.opened(of, actor, sends), of, actor)

    def opened(self, of: type[words.Screen], actor: words.Actor, sends: Mapping[str, Any] | None = None) -> Open:
        account = self.player.account(actor)
        window = self.window(account)
        self.go(window, of, sends)
        self.fit(window, of.viewport)
        if of.others_see is not None and self.arrives(window, self.player.library.find(of.others_see), of):
            self.sign_in(window, of, account)
        return window

    def go(self, window: Open, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> None:
        window.answers.clear()
        window.page.goto(self.address(of) + fill(of.path, sends or {}))
        window.screen = of

    @staticmethod
    def fit(window: Open, viewport: Viewport | None) -> None:
        """Lays the page out at the viewport's size, or at the browser's own size for None."""
        if viewport != window.viewport:
            width, height = (viewport.width, viewport.height) if viewport is not None else DEFAULT_SIZE
            window.page.set_viewport_size({"width": width, "height": height})
            window.viewport = viewport

    def window(self, account: Account | None) -> Open:
        key = id(account.actor) if account else 0
        if key not in self.open_for:
            self.open_for[key] = self._new_window()
        return self.open_for[key]

    def stranger(self, of: type[words.Screen]) -> None:
        """Opens a screen with no account, and checks that the person lands where the book says."""
        window, target = self._new_window(), self.player.library.find(of.others_see)
        try:
            self.go(window, of)
            if not self.arrives(window, target, of):
                raise Failed(of.__name__, "opened with no account", Mismatch(
                    f"shows {target.__name__}", f"showed {window.page.url}"), str(of.source))
            self._parts_only(window, target)
        finally:
            window.context.close()

    def arrives(self, window: Open, target: type[words.Screen], of: type[words.Screen]) -> bool:
        """Whether the person is sent to `target` before the screen shows."""
        first = next((part for part in of.parts().values() if part.when is None and not part.lists), None)
        for _ in self.tries(window, SHOWS_SECONDS):
            if urlsplit(window.page.url).path == target.path:
                return True
            if first and any(part_shown(first, each) for item in self.snapshot(window) for each in item.all()):
                return False
        return False

    def sign_in(self, window: Open, of: type[words.Screen], account: Account) -> None:
        target = self.player.library.find(of.others_see)
        book = self.player.library.home(target)
        acts = next((each for each in book.of(words.Interaction) if each.on is target), None)
        if acts is None:
            raise BookError(f"{book.module} has no interaction on {target.__name__}")
        self._parts_only(window, target)
        self.touch(window, acts, account.known())
        for _ in self.tries(window, SHOWS_SECONDS):
            if urlsplit(window.page.url).path == of.path:
                return
        raise Failed(acts.__name__, f"as {account.actor.role}", Mismatch(
            f"comes back to {of.__name__}", f"stayed on {window.page.url}"), str(acts.source))

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        self.fit(window, of.viewport)
        for part in (named(each, window.email or sends.get("email")) for each in touched(of)):
            found = window.page.get_by_role(part.role, name=part.called, exact=True)
            if part.role in TYPED:
                found.fill(str(sends[part.name]))
            else:
                found.click()
        window.email = introduced(of, sends) or window.email

    def watch(
        self, of: type[words.Screen], actor: words.Actor, shows: Callable[[Any], Any], limit: float, within: str
    ) -> View:
        """Waits on the window the person has open, which is never loaded again. A screen another one leads to arrives there."""
        window = self.window(self.player.account(actor))
        if window.screen is None:
            window = self.opened(of, actor)
        if self.player.aside is not None or window.screen is not of:
            return self._watched(window, of, actor, shows, limit, within)
        for _ in self.tries(window, limit):
            answer = self.read(window, of, actor)
            if shows(answer):
                return answer
        raise self._never(of, actor, shows, within)

    def _never(self, of: type[words.Screen], actor: words.Actor, shows: Callable[[Any], Any], within: str) -> NeverShown:
        return NeverShown(of.__name__, f"as {actor.role}", Mismatch(
            f"{inspect.getsource(shows).strip()} within {within}", "never showed it"), str(of.source))

    def read(self, window: Open, of: type[words.Screen], actor: words.Actor) -> View:
        """Holds the open page against the book until the two agree or the time is up."""
        account = self.player.account(actor)
        last: Mismatch | None = None
        for _ in self.tries(window, SHOWS_SECONDS):
            try:
                return self.judge(window, of, account)
            except Mismatch as mismatch:
                last = mismatch
        assert last is not None
        failed = Failed(of.__name__, f"as {actor.role}", last, str(of.source))
        failed.view = self.glanced
        return self.player.past(failed)

    def _watched(
        self, window: Open, of: type[words.Screen], actor: words.Actor, shows: Callable[[Any], Any], limit: float, within: str
    ) -> View:
        """Waits on what the page shows, whether or not the book agrees with it, and holds the page to the book once it shows."""
        account, unread = self.player.account(actor), None
        for _ in self.tries(window, limit):
            with suppress(Mismatch):
                self.judge(window, of, account)
            try:
                if shows(self.glanced):
                    return self.read(window, of, actor)
                unread = None
            except AttributeError as error:
                unread = error
        if unread is not None:
            raise unread
        raise self._never(of, actor, shows, within)

    def judge(self, window: Open, of: type[words.Screen], account: Account) -> View:
        seen = [each for item in self.snapshot(window) for each in item.all()]
        self.glanced = View(None, "")
        self.glanced.seen = Sight(seen)
        answer, raw = self._answer(window, of, account)
        answer.seen, self.glanced = self.glanced.seen, answer
        asked = self.player.asked(of, account, {})
        beside = framed(self.player.judge.outcomes, of, asked, window.email or account.known().get("email"), seen, answer)
        if layered(of):
            self._one_case(of, asked, seen, answer, raw, beside)
            return answer
        for part in of.parts().values():
            due = self._due(part, asked, answer)
            if due is None or part.lists:
                continue
            shown = any(part_shown(part, each) for each in seen)
            if shown:
                self.shown.add(id(part))
            if due and not shown:
                raise Mismatch(f'shows {part.role} "{part.called}"', f"showed {self._told(seen)}")
            if shown and not due and not same_part(part, beside):
                raise Mismatch(f'leaves out {part.role} "{part.called}" here', "showed it")
        for part in of.parts().values():
            if part.lists and hasattr(answer, part.lists):
                self._rows(of, part, seen, raw[part.lists])
        self._nothing_else(of, seen, beside)
        return answer

    def _one_case(self, of: type[words.Screen], asked: Asked, seen: list[Seen], answer: View, raw: dict[str, Any], beside: list[words.Part]) -> None:
        """Holds the page against the cases its last answer leaves, until one is what it shows."""
        outcomes, missed = self.player.judge.outcomes, list[Mismatch]()
        for row in outcomes.meant(of, asked, answer.met):
            if not isinstance(row.out[0], Shows):
                continue
            try:
                self._shows(of, row.out[0], seen, answer, raw, beside)
            except Mismatch as mismatch:
                missed.append(mismatch)
                continue
            outcomes.see(of, row)
            return
        raise missed[0] if missed else Mismatch("opens another screen", f"showed {self._told(seen)}")

    def _shows(self, of: type[words.Screen], case: Shows, seen: list[Seen], answer: View, raw: dict[str, Any], beside: list[words.Part]) -> None:
        due = parts_of(case, of)
        for part in of.parts().values():
            shown = any(part_shown(part, each) for each in seen)
            if part in due and not shown:
                raise Mismatch(f'shows {part.role} "{part.called}"', f"showed {self._told(seen)}")
            if shown and part not in due and not same_part(part, beside):
                raise Mismatch(f'leaves out {part.role} "{part.called}" here', "showed it")
        hold_claims(case, due, seen)
        for name, value in case.fields.items():
            lists = next((each for each in raw if answer.cells.get(each) is value), None)
            if lists is not None:
                blank = {each.removeprefix("in_"): text for each, text in case.fields.items() if each.startswith("in_")}
                self._rows(of, words.Part(name.removesuffix("s"), lists=lists), seen, [{**blank, **each} for each in raw[lists]])
        self._nothing_else(of, seen, beside)

    def snapshot(self, window: Open) -> list[Seen]:
        focus = window.page.locator("*:focus")
        held = read_snapshot(focus.first.aria_snapshot()) if focus.count() else []
        return focused_on(read_snapshot(window.page.locator("body").aria_snapshot()), held)

    def address(self, of: Any) -> str:
        return self.player.stack.addresses()[self.player.library.home(of).entry(of).address]

    def undeclared(self, book: Book) -> Iterator[tuple[type[words.Screen], str, str]]:
        """Each request a page made that its screen does not read."""
        for window in self.open_for.values():
            of = window.screen
            if of is None or self.player.library.home(of) is not book:
                continue
            known = [(self.address(each), each.route) for each in self._reads(of)]
            vendor = self.player.library.home(self.player.library.find(of.others_see)) if of.others_see else None
            signing = {self.player.stack.addresses()[entry.address] for entry in vendor.service.entries} if vendor else set()
            for method, url in window.asked:
                origin, path = arrived(self.player.stack, url)
                if origin in signing:
                    continue
                if not any(origin == address and route_matches(route, method, path) for address, route in known):
                    yield of, method, f"{origin}{path}"

    def _new_window(self) -> Open:
        if self.driver is None:
            from playwright.sync_api import sync_playwright

            self.driver = sync_playwright().start()
            self.browser = self.driver.chromium.launch()
        context = self.browser.new_context(ignore_https_errors=True)
        window = Open(context, context.new_page())
        window.page.on("response", lambda response: window.answers.append(response))
        window.page.on("request", lambda request: self._keep(window, request))
        return window

    def _keep(self, window: Open, request: Any) -> None:
        made = (request.method, request.url.split("?")[0])
        if request.resource_type in CALLING and made not in window.asked:
            window.asked.append(made)

    def _reads(self, of: type[words.Screen]) -> list[Any]:
        library = self.player.library
        return [library.named(each.dependency, each.operation) if isinstance(each, words.Call) else each for each in of.reads] + (
            self.player.judge.outcomes.asks(of) if layered(of) else [])

    def _answer(self, window: Open, of: type[words.Screen], account: Account) -> tuple[View, dict[str, Any]]:
        """The newest answer of each call the screen reads, held against that call's own book."""
        told, raw = View(None, ""), {}
        for read in self._reads(of):
            if self.player.library.home(read).vendor:
                continue
            origin = self.address(read)
            for response in reversed(window.answers):
                address, path = arrived(self.player.stack, response.url)
                if address != origin or not route_matches(read.route, response.request.method, path):
                    continue
                text = self._text(read, response)
                body = json.loads(text) if text.startswith(("{", "[")) else None
                asked = self.player.asked(read, account, {})
                view = self.player.judge.hold(read, asked, Said(response.status, text, body), overheard=True)
                told.__dict__.update({k: v for k, v in view.__dict__.items() if k not in ("made", "met", "cells", "seen")})
                told.met, told.cells = {**told.met, **view.met}, {**told.cells, **view.cells}
                raw.update(body if isinstance(body, dict) else {})
                break
            else:
                raise Mismatch(f"asks {read.__name__}", "never asked it")
        return told, raw

    def _text(self, read: Any, response: Any) -> str:
        from playwright.sync_api import Error

        try:
            return str(response.text())
        except Error as error:
            raise Mismatch(f"asks {read.__name__}", f"its answer was not kept: {error}") from None

    def _due(self, part: words.Part, asked: Asked, answer: View | None) -> bool | None:
        """Whether a part shows now. None when nothing the play knows can tell."""
        if part.when is None:
            return True
        if isinstance(part.when, words.Unreachable):
            return part.when.dependency is not None and part.when.dependency.book in self.player.judge.cut
        try:
            return self.player.judge.shown(part.when, asked, answer)
        except AttributeError:
            return None

    def _rows(self, of: type[words.Screen], part: words.Part, seen: list[Seen], due: list[dict[str, Any]]) -> None:
        rows = [each for each in seen if each.role == part.role and any(cell.role != "columnheader" for cell in each.inside)]
        heads = [each.name for each in seen if each.role == "columnheader"]
        if len(rows) != len(due):
            raise Mismatch(f"shows {len(due)} rows, one for each of {part.lists}", f"showed {len(rows)}")
        for row, entry in zip(rows, due, strict=True):
            cells = [each.name for each in row.inside if each.role == "cell"]
            for head, cell in zip(heads, cells, strict=False):
                name = next((name for name in entry if name.lower().startswith(head.lower())), None)
                if name is None:
                    self.uncompared.add(f"{of.__name__}: column {head} names no field of {part.lists}, its cells were not compared")
                elif not _same_cell(entry[name], cell):
                    raise Mismatch(f"shows {name} {short(entry[name])}", f"showed {short(cell)}")

    def _nothing_else(self, of: type[words.Screen], seen: list[Seen], beside: list[words.Part]) -> None:
        known = [*beside, *(part for part in of.parts().values() if not part.lists)]
        for each in seen:
            if each.role in self.told_roles and not any(part_shown(part, each) for part in known):
                raise Mismatch(f'names no {each.role} "{short(each.name, 60)}"', "showed it", kind="Missing")

    def _parts_only(self, window: Open, of: type[words.Screen]) -> None:
        seen: list[Seen] = []
        missing: list[words.Part] = []
        for _ in self.tries(window, SHOWS_SECONDS):
            seen = [each for item in self.snapshot(window) for each in item.all()]
            missing = [part for part in of.parts().values() if not any(part_shown(part, each) for each in seen)]
            if not missing:
                return
        raise Failed(of.__name__, "opened", Mismatch(
            f'shows {missing[0].role} "{missing[0].called}"', f"showed {self._told(seen)}"), str(of.source))

    def _told(self, seen: list[Seen]) -> str:
        return short(", ".join(f'{each.role} "{each.name}"' for each in seen if each.role in self.told_roles) or "nothing")


def _same_cell(value: Any, cell: str) -> bool:
    if isinstance(value, str):
        return " ".join(value.split()) == cell
    try:
        return json.loads(cell) == value
    except ValueError:
        return False
