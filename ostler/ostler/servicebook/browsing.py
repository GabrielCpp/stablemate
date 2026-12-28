"""One person's browser, and waiting on its page while it works."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from mimetypes import guess_type
from typing import Any
from urllib.parse import urlsplit

from ostler.servicebook import words
from ostler.servicebook.files import lacks, told
from ostler.servicebook.gestures import Accept, Box
from ostler.servicebook.naming import filled, goes_by
from ostler.servicebook.states import Shows
from ostler.servicebook.surfaces import Viewport

NETWORK_MOVED = "ERR_NETWORK_CHANGED"
RELOADS = 3
BLANK_TAB = "about:blank"
CALLING = {"fetch", "xhr", "eventsource", "ping", "websocket"}
UNTOLD = ("", "application/octet-stream")
DRAWN = ("text/html", "text/css", "text/javascript", "application/javascript", "image/", "font/")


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
    loaded: set[str] = field(default_factory=set)
    viewport: Viewport | None = None
    email: str | None = None
    passed: tuple[type[words.Screen], ...] = ()
    boxes: list[tuple[Box, str]] = field(default_factory=list)
    unnamed: list[str] = field(default_factory=list)
    saved: list[Any] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    losses: list[str] = field(default_factory=list)
    opening: bool = False
    beside: list[str] | None = None
    coming: int = 0

    def visit(self, address: str) -> None:
        """Opens an address. A browser drops what it is loading when the machine's network changes, so that load is made again."""
        self.answers.clear()
        self.lost.clear()
        self.opening = True
        for _ in range(RELOADS):
            try:
                self.page.goto(address)
                return
            except Exception as error:
                if NETWORK_MOVED not in str(error):
                    raise
        self.page.goto(address)

    def reopened(self) -> bool:
        """Loads a page again that lost part of itself, as long as nobody has acted on it."""
        if not self.opening or not self.lost:
            return False
        self.visit(self.page.url)
        return True

    def lacks(self) -> str:
        """What a page somebody acted on never got, for a reader who would blame the app."""
        return f", and lost {self.lost[0]} when the machine's network changed" if self.lost else ""

    def expect(self, touches: Iterable[Any], sends: Mapping[str, Any]) -> None:
        """Forgets what the last act saved, and holds ready the answers to the boxes the next one opens."""
        self.saved.clear()
        self.lost.clear()
        self.opening = False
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
        if case.saves is None:
            return None
        named = [each for each in self.saved if goes_by(case.saves.called, each.suggested_filename)]
        faults = [lacks(case.saves, each.path()) for each in named]
        if None in faults:
            return None
        wrong = [f"{each.suggested_filename}, which {fault}" for each, fault in zip(named, faults, strict=True)]
        return f"saves {case.saves}", f"saved {', '.join(wrong or [each.suggested_filename for each in self.saved]) or 'nothing'}"

    def saved_texts(self) -> tuple[str, ...]:
        """What a person reads in each file the last act saved, a file with no text left out."""
        return tuple(text for each in self.saved if (text := told(each.path())) is not None)

    def keep(self, request: Any) -> None:
        """Notes what the page itself asks for, a font it draws with apart. What its worker asks for is judged by the answer."""
        if request.service_worker is not None:
            return
        if self.beside is not None and request.is_navigation_request() and self._elsewhere(request, self.beside):
            return
        self.loaded.add(request.url.split("?")[0])
        if request.resource_type in CALLING and not named(request.url).startswith("font/"):
            self._made(request)

    def hear(self, answer: Any) -> None:
        """Keeps an answer. A worker that stores a file, or asks again for what the page loaded, makes no call of the app."""
        self.answers.append(answer)
        sent, content = answer.request, answer.headers.get("content-type", "")
        if content in UNTOLD:
            content = named(sent.url) or content
        if sent.service_worker is not None and sent.url.split("?")[0] not in self.loaded and not content.startswith(DRAWN):
            self._made(sent)

    def _made(self, request: Any) -> None:
        made = (request.method, request.url.split("?")[0])
        if made not in self.asked:
            self.asked.append(made)

    def lose(self, request: Any) -> None:
        """Notes a request nothing answered. One the page gave up, or the machine's network dropped, says nothing about the server."""
        if NETWORK_MOVED in (request.failure or ""):
            self.lost.append(f"{request.method} {urlsplit(request.url).path}")
            self.losses.append(self.lost[-1])
        elif request.failure != "net::ERR_ABORTED":
            self.answers.append(Lost(request))

    def _elsewhere(self, request: Any, beside: list[str]) -> bool:
        """Keeps the address another tab is sent to and closes that tab. The browser names no frame for a tab it is still opening."""
        from playwright.sync_api import Error

        try:
            frame = request.frame
        except Error:
            frame = None
        if frame is not None and (frame.page is self.page or frame.parent_frame is not None):
            return False
        if request.redirected_from is None:
            beside.append(request.url)
            self.coming += frame is None
        if frame is not None:
            frame.page.close()
        return True

    def follow(self, tab: Any) -> None:
        """Turns to a tab the page opened, as a person does, and back to the one before when it closes. A tab the book
        states by its address alone is closed, even one that arrives after the next act began."""
        if self.coming:
            self.coming -= 1
            tab.close()
            return
        if self.beside is not None:
            if tab.url != BLANK_TAB:
                tab.close()
            return
        before = self.page
        self.page, self.viewport = tab, None
        tab.on("download", lambda file: self.saved.append(file))
        tab.on("close", lambda _: self.back_to(before, tab))

    def back_to(self, before: Any, tab: Any) -> None:
        if self.page is tab and before is not None:
            self.page, self.viewport = before, None


def named(address: str) -> str:
    """The type a file's name tells, or nothing."""
    return guess_type(urlsplit(address).path)[0] or ""


def open_in(
    browser: Any,
    losses: list[str],
    *,
    offline: bool = False,
    video_dir: str | None = None,
    trace_dir: str | None = None,
) -> Open:
    options: dict[str, Any] = {"ignore_https_errors": True, "offline": offline}
    if video_dir:
        options["record_video_dir"] = video_dir
    context = browser.new_context(**options)
    if trace_dir:
        context.tracing.start(screenshots=True, snapshots=True)
    window = Open(context, None, losses=losses)
    context.on("page", window.follow)
    context.on("dialog", window.answer)
    context.on("response", window.hear)
    context.on("request", window.keep)
    context.on("requestfailed", window.lose)
    context.new_page()
    return window


def browsing(window: Any, seconds: float, step: float = 0.1, *, now: Callable[[], float] = time.monotonic) -> Iterator[None]:
    """Tries again until a try began with `seconds` passed, letting the browser deliver its events between tries."""
    began = now()
    end, reloads = began + seconds, RELOADS
    yield
    while began < end:
        window.page.wait_for_timeout(step * 1000)
        began = now()
        if reloads and window.reopened():
            end, reloads = began + seconds, reloads - 1
        yield
