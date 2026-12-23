"""What a person meets around a screen: the title of its tab or window, the web address an action opens outside it, and
the clipboard."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from ostler.servicebook import words
from ostler.servicebook.browsing import Open
from ostler.servicebook.case_parts import Row
from ostler.servicebook.clipboard import OfDesktop, OfPage
from ostler.servicebook.effects import Shows
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import filled, goes_by
from ostler.servicebook.values import Mismatch, short

UNREAD = "the book states {name}, which no play reads on a phone: name it in Unseen with kind=\"device\""


class AroundPage:
    """What stands around a page in a browser."""

    board: ClassVar[type[OfPage]] = OfPage

    def __init__(self) -> None:
        self.clipboard, self.sent, self.watched = self.board(), dict[str, Any](), False

    def title(self, window: Open) -> str:
        return str(window.page.title())

    def watch(self, window: Open, opens: bool) -> None:
        """Forgets the addresses opened so far. When one is due, a tab the next act opens is kept as its address and closed."""
        window.beside = [] if opens else None

    def opened(self, window: Open) -> list[str]:
        return list(window.beside or ())

    def ready(self, window: Open, rows: list[Row], sends: Mapping[str, Any]) -> None:
        """Clears what earlier acts left, so what is read after an action is what that action did."""
        self.clipboard.ready(window, rows, sends)
        self.sent = dict(sends)
        self.watched = any(isinstance(row.out[0], Shows) and row.out[0].opens is not None for row in rows)
        self.watch(window, self.watched)

    def hold(self, window: Open, of: type[words.Screen], case: Shows, raw: Mapping[str, Any]) -> None:
        self.clipboard.hold(window, case, raw)
        self.titled(window, of.window_title, raw) if case.window_title is None else self.titled(window, case.window_title, {**self.sent, **raw})
        if case.opens is None:
            return
        if not self.watched:
            raise BookError(f"{case} states opens outside an action, and a screen that is read opens no address")
        wanted, told = filled(case.opens, {**raw, **self.sent}), self.opened(window)
        if not any(goes_by(wanted, each) or goes_by(wanted, each.removesuffix("/")) for each in told):
            raise Mismatch(f'opens "{short(wanted)}"', f"opened {', '.join(short(each) for each in told) or 'no address'}")

    def titled(self, window: Open, stated: str | None, raw: Mapping[str, Any]) -> None:
        if stated is None:
            return
        wanted, shown = filled(stated, raw), self.title(window)
        if not goes_by(wanted, shown):
            raise Mismatch(f'is titled "{short(wanted)}"', f'was titled "{short(shown)}"')


class AroundApp(AroundPage):
    """What stands around the window of a desktop app."""

    board = OfDesktop

    def title(self, window: Open) -> str:
        return str(window.page.ask("title")["title"])

    def watch(self, window: Open, opens: bool) -> None:
        if opens:
            window.page.opened_session().forget_opened()

    def opened(self, window: Open) -> list[str]:
        return list(window.page.opened_session().opened())


class AroundPhone(AroundPage):
    """An app on a phone fills the screen, and a play there reads neither its clipboard nor the browser it hands over to."""

    def ready(self, window: Open, rows: list[Row], sends: Mapping[str, Any]) -> None:
        """Clears nothing, since nothing here is read."""

    def hold(self, window: Open, of: type[words.Screen], case: Shows, raw: Mapping[str, Any]) -> None:
        self.titled(window, of.window_title if case.window_title is None else case.window_title, raw)
        for name, stated in (("opens", case.opens), ("copied", case.copied)):
            if stated is not None:
                raise BookError(UNREAD.format(name=name))

    def titled(self, window: Open, stated: str | None, raw: Mapping[str, Any]) -> None:
        if stated is not None:
            raise BookError(UNREAD.format(name="window_title"))
