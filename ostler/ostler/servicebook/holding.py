"""The calls a journey holds back, so the look a page has only while it waits can be read."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ostler.servicebook import words
from ostler.servicebook.browsing import Lost, Open
from ostler.servicebook.judging import Failed, Mismatch
from ostler.servicebook.loading import BookError
from ostler.servicebook.values import View

if TYPE_CHECKING:
    from ostler.servicebook.play import Player

ANSWERS_SECONDS = 20
ASKED_SECONDS = 10


class Holding:
    """Keeps every request for a held call inside the browsers, and lets them go in the order they were made."""

    def __init__(self, player: Player) -> None:
        self.player = player
        self.held: dict[Any, list[tuple[Open, Any]]] = {}

    def hold(self, of: Any) -> None:
        if not issubclass(of, words.Endpoint):
            raise BookError(f"hold takes a call a page makes over HTTP, and {of.__name__} is none")
        if not self.held:
            for window in self.player.pages.open_for.values():
                self._stand_before(window)
        self.held.setdefault(of, [])

    def caught(self, of: Any) -> bool:
        """Whether a page asked the call since the hold, and waits for it."""
        return bool(self.held.get(of))

    def release(self, of: Any) -> View:
        """Lets the call through and holds each answer against its book, so what it changed is known from here on."""
        if of not in self.held:
            raise BookError(f"release names {of.__name__}, which no step held")
        windows = self.player.pages.open_for
        waiting = self._asked(of)
        del self.held[of]
        if not waiting:
            return self._missed(of, "asks it while it is held", "never asked it")
        answer = View(None, "")
        for actor, window, route in waiting:
            route.continue_()
            answer = self._answered(of, window, route.request, self.player.accounts[actor])
        if not self.held:
            for window in windows.values():
                window.context.unroute_all()
        return answer

    def _asked(self, of: Any) -> list[tuple[Any, Open, Any]]:
        """Each open page that asked the call, waited for because a page may pause after a key before it asks."""
        windows = self.player.pages.open_for
        for _ in self.player.pages.tries(next(iter(windows.values())), ASKED_SECONDS) if windows else ():
            if waiting := [(actor, window, route) for window, route in self.held[of]
                           for actor, each in windows.items() if each is window]:
                return waiting
        return []

    def drop(self) -> None:
        """Gives up every call still held, so none is left waiting when its browser closes."""
        for waiting in self.held.values():
            for _, route in waiting:
                route.abort()
        self.held.clear()

    def ready(self, window: Open) -> Open:
        """A browser opened while a call is held holds it too."""
        if self.held:
            self._stand_before(window)
        return window

    def _stand_before(self, window: Open) -> None:
        window.context.route("**/*", lambda route: self._meet(window, route))

    def _meet(self, window: Open, route: Any) -> None:
        request = route.request
        for of, waiting in self.held.items():
            if self.player.pages.calls.reached(of, request.method, request.url) is not None:
                waiting.append((window, route))
                return
        route.continue_()

    def _answered(self, of: Any, window: Open, request: Any, account: Any) -> View:
        for _ in self.player.pages.tries(window, ANSWERS_SECONDS):
            for place, answer in enumerate(window.answers):
                if answer.request is request:
                    if self._stopped(of):
                        answer = window.answers[place] = Lost(request)
                    return self.player.pages.calls.judged(of, answer, account, "let go by release")
        return self._missed(of, "answers once it is let go", "never answered")

    def _stopped(self, of: Any) -> bool:
        """Whether a step stopped what answers the call. An answer that still comes is a gateway's own, and tells nothing of the call."""
        address = self.player.library.home(of).entry(of).address
        return self.player.stack.behind(address) in self.player.entries.stopped

    def _missed(self, of: Any, expected: str, got: str) -> View:
        failed = Failed(of.__name__, "held back", Mismatch(expected, got), str(of.source))
        failed.view = View(None, "")
        return self.player.past(failed)
