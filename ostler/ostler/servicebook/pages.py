"""Opens a book's screens in a browser, acts on them, and reads what they show."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ostler.book.browser import DEFAULT_SIZE
from ostler.servicebook import signing, words
from ostler.servicebook.acting import act
from ostler.servicebook.around import AroundPage
from ostler.servicebook.asking import layered
from ostler.servicebook.browsing import Open, browsing, open_in
from ostler.servicebook.calls import Calls, Heard, NotThere, named_in, rests_at
from ostler.servicebook.case_parts import Row
from ostler.servicebook.gestures import CONTROLS
from ostler.servicebook.following import case_rows, followed, hold_cards
from ostler.servicebook.framing import elsewhere, framed, introduced, misfit
from ostler.servicebook.layout import OnPage, laid_under
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.judging import Account, Failed, NeverShown
from ostler.servicebook.nearest import Nearest, WaitedOut
from ostler.servicebook.play import Player
from ostler.servicebook.raising import Unheard
from ostler.servicebook.seen import (
    BUSY, FOCUSED, Seen, Sight, acts, called, hold_claims, marked, parts_of, placed, read_by, read_snapshot, rows_shown,
    stands_in,
)
from ostler.servicebook.states import GoesTo, Shows
from ostler.servicebook.surfaces import Viewport
from ostler.servicebook.values import Asked, Mismatch, View, fill, short
from ostler.servicebook.waiting import SHOWS_SECONDS

MOVED_MS = 500
HOLDS = ":is([role], button, a, input, select, textarea, table, ul, ol, form, section, main, dialog)"
TOLD_ROLES = {"heading", "table", "columnheader", "alert", "status", "paragraph", "dialog", "alertdialog"} | CONTROLS


class Pages:
    told_roles, places, surrounds = TOLD_ROLES, OnPage(), AroundPage

    def __init__(self, player: Player) -> None:
        self.player, self.open_for, self.closed = player, dict[int, Open](), list[Open]()
        self.driver: Any = None
        self.browser: Any = None
        self.uncompared: set[str] = set()
        self.shown: set[int] = set()
        self.glanced = View(None, "")
        self.calls, self.around, self.again, self.waited = Calls(player), self.surrounds(), Unheard(), WaitedOut(player)
        self.video_dir: str | None = None
        self.trace_dir: str | None = None
        self.screenshot_dir: str | None = None

    @property
    def has_open_windows(self) -> bool:
        return bool(self.open_for)

    def finish_scenario(self, safe: str) -> tuple[Path | None, Path | None, Path | None]:
        shot_path: Path | None = None
        video_path: Path | None = None
        trace_path: Path | None = None
        windows = list(self.open_for.values())
        self.open_for.clear()
        for idx, window in enumerate(windows):
            suffix = "" if idx == 0 else f"-{idx}"
            if self.screenshot_dir and window.page is not None:
                candidate = Path(self.screenshot_dir) / f"{safe}{suffix}-end.png"
                with suppress(Exception):
                    window.page.screenshot(path=str(candidate), full_page=False)
                if candidate.is_file() and candidate.stat().st_size > 0 and shot_path is None:
                    shot_path = candidate
            video_obj = getattr(window.page, "video", None) if window.page is not None else None
            if self.trace_dir:
                candidate_trace = Path(self.trace_dir) / f"{safe}{suffix}.zip"
                with suppress(Exception):
                    window.context.tracing.stop(path=str(candidate_trace))
                if candidate_trace.is_file() and candidate_trace.stat().st_size > 0 and trace_path is None:
                    trace_path = candidate_trace
            self.closed.append(window)
            with suppress(Exception):
                window.context.close()
            if video_obj is not None:
                with suppress(Exception):
                    raw_video = Path(str(video_obj.path()))
                    if raw_video.is_file() and raw_video.stat().st_size > 0 and video_path is None:
                        video_path = raw_video
        return shot_path, video_path, trace_path

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return browsing(window, seconds)

    def close(self) -> None:
        if self.browser is not None:
            self.browser.close()
        if self.driver is not None:
            self.driver.stop()

    def printed(self) -> str:
        return ""

    def wrote(self) -> str:
        return ""

    def hidden(self) -> set[str]:
        return set()

    def restart(self) -> None:
        raise BookError("a page entry restarts with the server behind its address, and no browser restarts")

    def clear(self) -> None:
        """Closes every person's browser, so the next step opens one with nothing kept."""
        while self.open_for:
            self.closed.append(self.open_for.popitem()[1])
            self.closed[-1].context.close()

    def perform(self, of: Any, actor: words.Actor | None, sends: Mapping[str, Any]) -> View:
        if actor is None:
            return signing.visit(self, of, sends)
        if issubclass(of, words.Screen):
            return self.show(of, actor, sends)
        account = self.player.account(actor)
        window = self.window(account)
        given = {name: self.player.value(each, of.__module__) for name, each in sends.items()}
        heard = Heard(len(window.answers), stood=named_in(self.glance(window)) if layered(of) else set())
        self.around.ready(window, self.calls.rows(of, heard, account) if layered(of) else [], given)
        self.touch(window, of, {**account.known(), **given})
        return self.after(window, of, account, heard)

    def after(self, window: Open, of: type[words.Interaction], account: Account, heard: Heard) -> View:
        """Holds what follows an action against the cases its calls' answers leave, until one is what one reading shows."""
        if not layered(of):
            return self.read(window, of.leads_to or of.on, account.actor)
        window.used.append(of)
        rested, nearest = None, Nearest(Failed(of.__name__, "", Mismatch("gives a case", "gave none"), str(of.source)))
        for _ in self.tries(window, SHOWS_SECONDS):
            seen = self.glance(window)
            self.calls.follow(window.answers, of, heard, account)
            rows = self.calls.rows(of, heard, account)
            if not rows:
                raise BookError(f"{of.__name__}.result gives no case for what its calls answered")
            for row in rows:
                target = self._leads(row) or of
                try:
                    answer = self._fits(window, of, row, heard, account, seen)
                except Mismatch as mismatch:
                    blamed = of if isinstance(mismatch, NotThere) else target
                    failed = Failed(blamed.__name__, f"as {account.actor.role}", mismatch, str(blamed.source))
                    nearest.missed(failed, self.glanced, self._leads(row) or of.on, row.out[0] if isinstance(row.out[0], Shows) else None)
                    continue
                if target is not of or not heard.may_move_on(rows, self.glance(window)):
                    return self._land(window, of, row, answer)
                rested = row, answer
            if len(rows) == 1 and self.waited.holds(nearest.failed):
                break
        if rested is not None:
            return self._land(window, of, *rested)
        return self.waited.past(nearest.failed, window.lacks())

    def _fits(self, window: Open, of: type[words.Interaction], row: Row, heard: Heard, account: Account, seen: list[Seen]) -> View:
        if (call := self.calls.unasked(of, row, heard)) is not None:
            raise NotThere(f"asks {call.__name__}", "never asked it")
        if (fault := window.box_fault()) is not None:
            raise NotThere(*fault)
        if (target := self._leads(row)) is not None:
            self.stands_at(window, target)
            return self.judge(window, target, account, seen)
        if isinstance(goes := row.out[0], Shows):
            if (fault := window.save_fault(goes)) is not None:
                raise NotThere(*fault)
            self.glance(window, seen)
            beside = self._beside(window, of.on, self.player.asked(of.on, account, {}), account, seen, heard.view)
            self._shows(window, of.on, goes, seen, heard.view, heard.raw, beside)
            self.glanced.seen = Sight(seen, window.saved_texts() if goes.saves is not None else ())
            return self.glanced
        raise BookError(f"{of.__name__}.result gives {goes}, and an interaction shows or goes to a screen")

    def _leads(self, row: Row) -> type[words.Screen] | None:
        return self.player.library.find(row.out[0].given[0]) if isinstance(row.out[0], GoesTo) else None

    def _land(self, window: Open, of: type[words.Interaction], row: Row, answer: View) -> View:
        self.player.judge.outcomes.see(of, row)
        self.stay(window, self._leads(row) or of.on)
        return answer

    def _beside(self, window: Open, of: type[words.Screen], asked: Asked, account: Account, seen: list[Seen], answer: View) -> list[words.Part]:
        email, shell = window.email or account.known().get("email"), self.calls.shell(window.answers, of, account)
        return framed(self.player.judge.outcomes, of, asked, email, read_by(seen, email), {**shell, **answer.met})

    @staticmethod
    def stay(window: Open, of: type[words.Screen]) -> None:
        window.screen = of
        window.used.append(of)

    def stands_at(self, window: Open, of: type[words.Screen]) -> None:
        if not self.at(window, of):
            raise NotThere(f"goes to {of.__name__}, which opens {of.path}", f"stayed on {urlsplit(window.page.url).path}")

    def at(self, window: Open, of: type[words.Screen]) -> bool:
        return rests_at(of, urlsplit(window.page.url).path, self.player.library)

    def where(self, window: Open) -> str:
        return window.page.url

    def show(self, of: type[words.Screen], actor: words.Actor, sends: Mapping[str, Any] | None = None) -> View:
        """Opens a screen the way a person does, signing in on the way, and judges what it shows."""
        window = self.opened(of, actor, sends)
        answer = self.read(window, window.screen or of, actor)
        answer.passed = window.passed
        return answer

    def opened(self, of: type[words.Screen], actor: words.Actor, sends: Mapping[str, Any] | None = None) -> Open:
        window = self.window(account := self.player.account(actor))
        self.go(window, of, sends)
        self.fit(window, of.viewport)
        window.passed = signing.enter(self, window, of, account)
        return window

    def go(self, window: Open, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> None:
        window.visit(self.calls.address(of) + fill(of.path, sends or {}))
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

    def stranger(self, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> View:
        """Opens a screen with no account, checks that the person lands where the book says, and gives what they see."""
        window = self._new_window()
        try:
            self.go(window, of, sends)
            return signing.stranger(self, window, of)
        finally:
            window.context.close()

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        self.fit(window, of.viewport)
        window.expect(acts(of), sends)
        act(window.page, of, window.email or sends.get("email"), sends)
        window.email = introduced(of, sends) or window.email

    def watch(
        self, of: type[words.Screen], actor: words.Actor, shows: Callable[[Any], Any], limit: float, within: str
    ) -> View:
        """Waits on the window the person has open, which is never loaded again. A screen another one leads to arrives there."""
        window = self.window(self.player.account(actor))
        if window.screen is None:
            window = self.opened(of, actor)
        if self.player.scenario or window.screen is not of:
            return self._watched(window, of, actor, shows, limit, within)
        try:
            with self.player.setting_up():
                for _ in self.tries(window, limit):
                    answer = self.read(window, of, actor)
                    if shows(answer):
                        return answer
        except Failed as failed:
            return self.player.past(failed)
        raise self._never(of, actor, shows, within)

    def _never(self, of: type[words.Screen], actor: words.Actor, shows: Callable[[Any], Any], within: str) -> NeverShown:
        return NeverShown(of.__name__, f"as {actor.role}", Mismatch(
            f"{inspect.getsource(shows).strip()} within {within}", f"never showed it, and last showed {self._told(self.glanced.seen.items if self.glanced.seen else ())}"), str(of.source))

    def read(self, window: Open, of: type[words.Screen], actor: words.Actor) -> View:
        """Holds the open page against the book until the two agree or the time is up."""
        account = self.player.account(actor)
        failed: Failed | None = None
        for _ in self.tries(window, SHOWS_SECONDS):
            try:
                return self.judge(window, of, account)
            except Mismatch as mismatch:
                failed = Failed(of.__name__, f"as {actor.role}", mismatch, str(of.source))
                failed.view = self.glanced
            if self.waited.holds(failed):
                break
        assert failed is not None
        return self.waited.past(failed, window.lacks())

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

    def judge(self, window: Open, of: type[words.Screen], account: Account, seen: list[Seen] | None = None) -> View:
        seen = self.glance(window, seen)
        if (fault := window.box_fault()) is not None:
            raise Mismatch(*fault)
        heard = self.calls.newest(window.answers, of, account)
        answer, asked = heard.view, self.player.asked(of, account, {})
        answer.seen, self.glanced = self.glanced.seen, answer
        beside = self._beside(window, of, asked, account, seen, answer)
        if layered(of):
            self._one_case(window, of, account, seen, heard, beside)
            return answer
        among = [*of.parts().values(), *beside]
        due = {part: wanted for part in of.parts().values() if not part.lists and (wanted := self._due(part, asked, answer)) is not None}
        shown = [part for part in due if stands_in(part, among, seen)]
        self.shown |= {id(part) for part in shown}
        self._fit(of, shown, [part for part, wanted in due.items() if wanted], beside, seen)
        for part, lists in ((each, each.lists) for each in of.parts().values() if each.lists and hasattr(answer, each.lists)):
            self.uncompared |= rows_shown(of, part, seen, heard.raw[lists])
        self._nothing_else(of, seen, beside)
        self.places.fits(window)
        self.around.titled(window, of.window_title, heard.raw)
        return answer

    def glance(self, window: Open, seen: list[Seen] | None = None) -> list[Seen]:
        seen = [each for item in self.snapshot(window) for each in item.all()] if seen is None else seen
        self.glanced = View(None, "")
        self.glanced.seen = Sight(seen)
        return seen

    def _one_case(self, window: Open, of: type[words.Screen], account: Account, seen: list[Seen], heard: Heard, beside: list[words.Part]) -> None:
        """Holds the page against the cases its last answer leaves, until one is what it shows."""
        outcomes, asked, missed = self.player.judge.outcomes, self.player.asked(of, account, {}), list[Mismatch]()
        meant = self.calls.without(of, heard, account) if heard.skipped else outcomes.meant(of, asked, heard.view.met)
        for row, case in [(row, case) for row in meant if isinstance(case := row.out[0], Shows)]:
            try:
                self._shows(window, of, case, seen, heard.view, heard.raw, beside)
            except Mismatch as mismatch:
                missed.append(mismatch)
                continue
            outcomes.see(of, row)
            return
        raise missed[0] if missed else elsewhere(outcomes, of, meant, self._told(seen))

    def _shows(self, window: Open, of: type[words.Screen], case: Shows, seen: list[Seen], answer: View, raw: dict[str, Any], beside: list[words.Part]) -> None:
        stated, beside = parts_of(case, of), [*beside, *laid_under(case)]
        parts = dict.fromkeys([*of.parts().values(), *stated])
        shown = [part for part in parts if stands_in(part, [*parts, *beside], seen)]
        due = followed(stated, shown, raw)
        self._fit(of, shown, due, beside, seen)
        hold_cards(due, raw, seen)
        hold_claims(case, due, seen)
        self.places.hold(window, case, due, seen)
        self.around.hold(window, of, case, raw)
        self.uncompared |= case_rows(of, case, answer, raw, seen)
        self._nothing_else(of, seen, [*beside, *due])
        self.again.hold(case, due)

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
        self.settle()
        yield from (told for home, told in self.calls.unstated if home is book)

    def settle(self) -> None:
        self.calls.settle([*self.closed, *self.open_for.values()])

    def _new_window(self) -> Open:
        if self.driver is None:
            from playwright.sync_api import sync_playwright

            self.driver = sync_playwright().start()
            self.browser = self.driver.chromium.launch()
        return self.player.entries.holding.ready(
            open_in(
                self.browser,
                self.player.losses,
                offline=self.player.entries.offline,
                video_dir=self.video_dir,
                trace_dir=self.trace_dir,
            )
        )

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

    def _fit(self, of: type[words.Screen], shown: list[words.Part], due: Collection[words.Part], beside: list[words.Part], seen: list[Seen]) -> None:
        if (wrong := misfit(shown, due, beside, self._told(seen), self._unnamed(of, seen, [*beside, *due]))) is not None:
            raise wrong

    def _nothing_else(self, of: type[words.Screen], seen: list[Seen], beside: list[words.Part]) -> None:
        if new := self._unnamed(of, seen, beside):
            raise Mismatch(f"names no {', no '.join(new)}", f"showed {'it' if len(new) == 1 else 'them'}", kind="Missing")

    def _unnamed(self, of: type[words.Screen], seen: list[Seen], beside: list[words.Part]) -> list[str]:
        known = [*beside, *(part for part in of.parts().values() if not part.lists)]
        chosen = {"radio"} if any(part.role == "radiogroup" for part in known) else set[str]()
        told = {id(each) for part in known for each in placed(part, seen)}
        return list(dict.fromkeys(f'{each.role} "{short(each.name, 60)}"' for each in seen
                                  if each.role in self.told_roles - chosen and id(each) not in told and (each.name or each.role != "paragraph")))

    def parts_only(self, window: Open, of: type[words.Screen]) -> None:
        seen: list[Seen] = []
        missing: list[words.Part] = []
        for _ in self.tries(window, SHOWS_SECONDS):
            seen = [each for item in self.snapshot(window) for each in item.all()]
            missing = [part for part in of.parts().values() if not placed(part, seen)]
            if not missing:
                return
        raise Failed(of.__name__, "opened", Mismatch(
            f"shows {called(missing[0])}", f"showed {self._told(seen)}"), str(of.source))

    def _told(self, seen: Sequence[Seen]) -> str:
        return short(", ".join(f'{each.role} "{each.name}"' for each in seen if each.role in {*self.told_roles, "text"} and (each.name or each.role != "paragraph")) or "nothing", most=4000)
