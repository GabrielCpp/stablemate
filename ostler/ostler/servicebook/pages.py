"""Opens a book's screens in a browser, acts on them, and reads what they show."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterator, Mapping
from contextlib import suppress
from typing import Any
from urllib.parse import urlsplit

from ostler.book.browser import DEFAULT_SIZE
from ostler.servicebook import words
from ostler.servicebook.acting import act
from ostler.servicebook.asking import layered
from ostler.servicebook.browsing import Open, browsing
from ostler.servicebook.calls import Calls, Heard, NotThere, named_in
from ostler.servicebook.case_parts import Row
from ostler.servicebook.clipboard import OfPage
from ostler.servicebook.framing import framed, introduced, same_part
from ostler.servicebook.layout import OnPage
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.judging import Account, Failed, NeverShown
from ostler.servicebook.nearest import Nearest
from ostler.servicebook.outcomes import parts_of
from ostler.servicebook.play import Player
from ostler.servicebook.seen import BUSY, FOCUSED, Seen, Sight, hold_claims, marked, part_shown, read_snapshot, rows_shown
from ostler.servicebook.states import GoesTo, Shows
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.values import Asked, Mismatch, View, fill, short
from ostler.servicebook.wire import route_matches

SHOWS_SECONDS = 20
MOVED_MS = 500
HOLDS = ":is([role], button, a, input, select, textarea, table, ul, ol, form, section, main, dialog)"
TOLD_ROLES = {"heading", "table", "columnheader", "alert", "status", "button", "textbox", "link", "paragraph", "dialog"}
CALLING = {"fetch", "xhr", "eventsource", "ping", "websocket"}


class Pages:
    told_roles, places = TOLD_ROLES, OnPage()

    def __init__(self, player: Player) -> None:
        self.player, self.open_for = player, dict[int, Open]()
        self.driver: Any = None
        self.browser: Any = None
        self.uncompared: set[str] = set()
        self.shown: set[int] = set()
        self.glanced = View(None, "")
        self.calls, self.clipboard = Calls(player), OfPage()

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return browsing(window, seconds)

    def close(self) -> None:
        if self.browser is not None:
            self.browser.close()
        if self.driver is not None:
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
        heard = Heard(len(window.answers), stood=named_in(self.glance(window)) if layered(of) else set())
        self.clipboard.ready(window, self.calls.rows(of, heard, account) if layered(of) else [], given)
        self.touch(window, of, {**account.known(), **given})
        return self.after(window, of, account, heard)

    def after(self, window: Open, of: type[words.Interaction], account: Account, heard: Heard) -> View:
        """Holds what follows an action against the cases its calls' answers leave, until one is what the person has."""
        if not layered(of):
            return self.read(window, of.leads_to or of.on, account.actor)
        window.used.append(of)
        rested, nearest = None, Nearest(Failed(of.__name__, "", Mismatch("gives a case", "gave none"), str(of.source)))
        for _ in self.tries(window, SHOWS_SECONDS):
            self.glance(window)
            self.calls.follow(window.answers, of, heard, account)
            rows = self.calls.rows(of, heard, account)
            if not rows:
                raise BookError(f"{of.__name__}.result gives no case for what its calls answered")
            for row in rows:
                target = self._leads(row) or of
                try:
                    answer = self._fits(window, of, row, heard, account)
                except Mismatch as mismatch:
                    blamed = of if isinstance(mismatch, NotThere) else target
                    failed = Failed(blamed.__name__, f"as {account.actor.role}", mismatch, str(blamed.source))
                    nearest.missed(failed, self.glanced, (self._leads(row) or of.on).parts().values())
                    continue
                if target is not of or not heard.may_move_on(rows, self.glance(window)):
                    return self._land(window, of, row, answer)
                rested = row, answer
        if rested is not None:
            return self._land(window, of, *rested)
        return self.player.past(nearest.failed)

    def _fits(self, window: Open, of: type[words.Interaction], row: Row, heard: Heard, account: Account) -> View:
        if (call := self.calls.unasked(of, row, heard)) is not None:
            raise NotThere(f"asks {call.__name__}", "never asked it")
        if (target := self._leads(row)) is not None:
            self.stands_at(window, target)
            return self.judge(window, target, account)
        if isinstance(goes := row.out[0], Shows):
            seen = self.glance(window)
            beside = self._beside(window, of.on, self.player.asked(of.on, account, {}), account, seen, heard.view)
            self._shows(window, of.on, goes, seen, heard.view, heard.raw, beside)
            return self.glanced
        raise BookError(f"{of.__name__}.result gives {goes}, and an interaction shows or goes to a screen")

    def _leads(self, row: Row) -> type[words.Screen] | None:
        return self.player.library.find(row.out[0].given[0]) if isinstance(row.out[0], GoesTo) else None

    def _land(self, window: Open, of: type[words.Interaction], row: Row, answer: View) -> View:
        self.player.judge.outcomes.see(of, row)
        self.stay(window, self._leads(row) or of.on)
        return answer

    def _beside(self, window: Open, of: type[words.Screen], asked: Asked, account: Account, seen: list[Seen], answer: View) -> list[words.Part]:
        return framed(self.player.judge.outcomes, of, asked, window.email or account.known().get("email"), seen, answer)

    @staticmethod
    def stay(window: Open, of: type[words.Screen]) -> None:
        window.screen = of
        window.used.append(of)

    def stands_at(self, window: Open, of: type[words.Screen]) -> None:
        at, path = urlsplit(window.page.url).path, urlsplit(of.path).path
        if not route_matches(f"GET {path}", "GET", at):
            raise NotThere(f"goes to {of.__name__}, which opens {of.path}", f"stayed on {at}")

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
        window.page.goto(self.calls.address(of) + fill(of.path, sends or {}))
        self.stay(window, of)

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
        act(window.page, of, window.email or sends.get("email"), sends)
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
        seen = self.glance(window)
        answer, raw = self.calls.newest(window.answers, of, account)
        answer.seen, self.glanced = self.glanced.seen, answer
        asked = self.player.asked(of, account, {})
        beside = self._beside(window, of, asked, account, seen, answer)
        if layered(of):
            self._one_case(window, of, asked, seen, answer, raw, beside)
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
                self.uncompared |= rows_shown(of, part, seen, raw[part.lists])
        self._nothing_else(of, seen, beside)
        self.places.fits(window)
        return answer

    def glance(self, window: Open) -> list[Seen]:
        seen = [each for item in self.snapshot(window) for each in item.all()]
        self.glanced = View(None, "")
        self.glanced.seen = Sight(seen)
        return seen

    def _one_case(self, window: Open, of: type[words.Screen], asked: Asked, seen: list[Seen], answer: View, raw: dict[str, Any], beside: list[words.Part]) -> None:
        """Holds the page against the cases its last answer leaves, until one is what it shows."""
        outcomes, missed = self.player.judge.outcomes, list[Mismatch]()
        for row in outcomes.meant(of, asked, answer.met):
            if not isinstance(row.out[0], Shows):
                continue
            try:
                self._shows(window, of, row.out[0], seen, answer, raw, beside)
            except Mismatch as mismatch:
                missed.append(mismatch)
                continue
            outcomes.see(of, row)
            return
        raise missed[0] if missed else Mismatch("opens another screen", f"showed {self._told(seen)}")

    def _shows(self, window: Open, of: type[words.Screen], case: Shows, seen: list[Seen], answer: View, raw: dict[str, Any], beside: list[words.Part]) -> None:
        due = parts_of(case, of)
        for part in dict.fromkeys([*of.parts().values(), *due]):
            shown = any(part_shown(part, each) for each in seen)
            if part in due and not shown:
                raise Mismatch(f'shows {part.role} "{part.called}"', f"showed {self._told(seen)}")
            if shown and part not in due and not same_part(part, beside):
                raise Mismatch(f'leaves out {part.role} "{part.called}" here', "showed it")
        hold_claims(case, due, seen)
        self.places.hold(window, case, due, seen)
        self.clipboard.hold(window, case, raw)
        for name, value in case.fields.items():
            lists = next((each for each in raw if answer.cells.get(each) is value), None)
            if lists is not None:
                blank = {each.removeprefix("in_"): text for each, text in case.fields.items() if each.startswith("in_")}
                self.uncompared |= rows_shown(of, words.Part(name.removesuffix("s"), lists=lists), seen, [{**blank, **each} for each in raw[lists]])
        self._nothing_else(of, seen, [*beside, *due])

    def snapshot(self, window: Open) -> list[Seen]:
        held, busy = self._first(window, "*:focus"), self._first(window, f'{HOLDS}[aria-busy="true"]')
        return marked(marked(read_snapshot(window.page.locator("body").aria_snapshot()), held, FOCUSED), busy, BUSY)

    def _first(self, window: Open, selector: str) -> list[Seen]:
        """The first element the selector finds, read again when the page moved on between finding it and reading it."""
        from playwright.sync_api import TimeoutError as Moved

        found = window.page.locator(selector)
        for _ in self.tries(window, SHOWS_SECONDS):
            if not found.count():
                break
            with suppress(Moved):
                return read_snapshot(found.first.aria_snapshot(timeout=MOVED_MS))
        return []

    def undeclared(self, book: Book) -> Iterator[tuple[type[words.Screen], str, str]]:
        """Each request a page made that no screen it showed and no action on it states."""
        for window in self.open_for.values():
            yield from self.calls.undeclared(window.asked, window.used, book)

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

    def _nothing_else(self, of: type[words.Screen], seen: list[Seen], beside: list[words.Part]) -> None:
        known = [*beside, *(part for part in of.parts().values() if not part.lists)]
        new = dict.fromkeys(f'{each.role} "{short(each.name, 60)}"' for each in seen if each.role in self.told_roles and not any(part_shown(part, each) for part in known))
        if new:
            raise Mismatch(f"names no {', no '.join(new)}", f"showed {'it' if len(new) == 1 else 'them'}", kind="Missing")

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
