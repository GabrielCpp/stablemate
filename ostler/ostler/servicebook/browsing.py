"""One person's browser, and waiting on its page while it works."""

from __future__ import annotations

import time
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.gestures import Accept, Box
from ostler.servicebook.naming import filled, goes_by
from ostler.servicebook.states import Shows
from ostler.servicebook.surfaces import Viewport

CALLING = {"fetch", "xhr", "eventsource", "ping", "websocket"}


@dataclass(frozen=True)
class Lost:
    """A request that got no answer, because nothing answered at its address."""

    request: Any

    @property
    def url(self) -> str:
        return self.request.url


@dataclass
class Open:
    """One person's browser: the page it shows and what that page asked for."""

    context: Any
    page: Any
    screen: type[words.Screen] | None = None
    used: list[Any] = field(default_factory=list)
    answers: list[Any] = field(default_factory=list)
    asked: list[tuple[str, str]] = field(default_factory=list)
    viewport: Viewport | None = None
    email: str | None = None
    passed: tuple[type[words.Screen], ...] = ()
    boxes: list[tuple[Box, str]] = field(default_factory=list)
    unnamed: list[str] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)

    def expect(self, touches: Iterable[Any], sends: Mapping[str, Any]) -> None:
        """Forgets what the last act saved, and holds ready the answers to the boxes the next one opens."""
        self.saved.clear()
        self.boxes = [(each, filled(each.text, sends)) for each in touches if isinstance(each, Box)]

    def answer(self, shown: Any) -> None:
        """Answers a box the browser draws as the book says, and cancels one the book does not name."""
        if shown.type == "beforeunload":
            shown.accept()
        elif self.boxes and goes_by(self.boxes[0][1], shown.message):
            accepts = isinstance(self.boxes.pop(0)[0], Accept)
            shown.accept() if accepts else shown.dismiss()
        else:
            self.unnamed.append(shown.message)
            shown.dismiss()

    def box_fault(self) -> tuple[str, str] | None:
        """What the boxes the browser drew have against the book, as what it says and what happened."""
        asked = f'asked "{self.unnamed[0]}"' if self.unnamed else "asked nothing"
        if self.boxes:
            return f'asks "{self.boxes[0][1]}"', asked
        return (f'names no box "{self.unnamed[0]}"', asked) if self.unnamed else None

    def save_fault(self, case: Shows) -> tuple[str, str] | None:
        if case.saves is None or any(goes_by(case.saves, each) for each in self.saved):
            return None
        return f'saves "{case.saves}"', f"saved {', '.join(self.saved) or 'nothing'}"

    def keep(self, request: Any) -> None:
        made = (request.method, request.url.split("?")[0])
        if request.resource_type in CALLING and made not in self.asked:
            self.asked.append(made)

    def lose(self, request: Any) -> None:
        """Notes a request nothing answered. One the page gave up itself, by moving on, says nothing about the server."""
        if request.failure != "net::ERR_ABORTED":
            self.answers.append(Lost(request))

    def follow(self, tab: Any) -> None:
        """Turns to a tab the page opened, as a person does, and back to the one before when it closes."""
        before = self.page
        self.page, self.viewport = tab, None
        tab.on("download", lambda file: self.saved.append(file.suggested_filename))
        tab.on("close", lambda _: self.back_to(before, tab))

    def back_to(self, before: Any, tab: Any) -> None:
        if self.page is tab and before is not None:
            self.page, self.viewport = before, None


def open_in(browser: Any) -> Open:
    context = browser.new_context(ignore_https_errors=True)
    window = Open(context, None)
    context.on("page", window.follow)
    context.on("dialog", window.answer)
    context.on("response", lambda answer: window.answers.append(answer))
    context.on("request", window.keep)
    context.on("requestfailed", window.lose)
    context.new_page()
    return window


def browsing(window: Any, seconds: float, step: float = 0.1) -> Iterator[None]:
    """Tries again until `seconds` have passed, letting the browser deliver its events between tries."""
    end = time.monotonic() + seconds
    yield
    while time.monotonic() < end:
        window.page.wait_for_timeout(step * 1000)
        yield
