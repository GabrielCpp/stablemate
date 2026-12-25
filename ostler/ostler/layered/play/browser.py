"""The app's page in a real browser: read as a screen reader reads it, and used as a person uses it."""
from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

import yaml

from ostler.layered.play.drawn import WORDS, Line

NODE = re.compile(r'^([\w-]+)(?: "((?:[^"\\]|\\.)*)")?((?: \[[^\]]*\])*)$')
READ_WHOLE = ("heading", "button", "link", "img", "checkbox", "switch", "radio", "progressbar", "tab", "menuitem")
BOXES = ("textbox", "searchbox", "spinbutton", "combobox", "slider", "listbox")
ANNOUNCED = ("alert", "status")
SELECTED = "e => typeof e.value === 'string' ? [e.value, e.selectionStart, e.selectionEnd] : null"
PATIENCE = 5.0


@dataclass
class Shown:
    lines: list[Line]
    title: str
    address: str
    focus: Line | None = None
    typed: str | None = None
    selected: tuple[int, int] | None = None


class Lost(Exception):
    """The page did not open, or did not let a person do what the book says."""


class Window(Protocol):
    def open(self, path: str) -> None: ...

    def read(self) -> Shown: ...

    def use(self, what: str, line: Line, nth: int, value: Any) -> None: ...

    def wait(self, seconds: float) -> None: ...


class Browser:
    """One browser with one page. What the app keeps in the browser stays until it closes."""

    def __init__(self, address: str) -> None:
        self.address = address.rstrip("/")

    def __enter__(self) -> "Browser":
        from playwright.sync_api import sync_playwright

        self.runs = sync_playwright().start()
        self.browser = self.runs.chromium.launch()
        self.page = self.browser.new_context().new_page()
        self.page.set_default_timeout(PATIENCE * 1000)
        return self

    def __exit__(self, *_: object) -> None:
        self.browser.close()
        self.runs.stop()

    def open(self, path: str) -> None:
        self._try(lambda: self.page.goto(self.address + path, wait_until="commit"), f"{path} does not open")

    def read(self) -> Shown:
        came = urlsplit(self.page.url)
        focused = self.page.locator(":focus")
        focus = typed = selected = None
        if focused.count() == 1:
            focus = next(iter(seen(focused.aria_snapshot())), None)
            typed, start, end = focused.evaluate(SELECTED) or (None, None, None)
            selected = None if start is None or end is None else (start, end)
        return Shown(seen(self.page.locator("body").aria_snapshot()), self.page.title(),
                     came.path + (f"?{came.query}" if came.query else ""), focus, typed, selected)

    def use(self, what: str, line: Line, nth: int, value: Any) -> None:
        role: Any = line.role
        found = self.page.get_by_role(role, name=line.text, exact=True).nth(nth)
        acts: dict[str, Callable[[], Any]] = {"type": lambda: found.fill(value), "key": lambda: found.press(value)}
        self._try(acts.get(what, found.click), f"a person cannot {what} {line.role} {line.text!r}")

    def _try(self, does: Callable[[], Any], lost: str) -> None:
        from playwright.sync_api import Error

        try:
            does()
        except Error as gone:
            raise Lost(f"{lost}: {gone.message.splitlines()[0]}") from gone

    def wait(self, seconds: float) -> None:
        self.page.wait_for_timeout(seconds * 1000)


def seen(snapshot: str) -> list[Line]:
    """The lines of an accessibility snapshot, with every box that only groups taken away."""
    found = [line for node in yaml.load(snapshot, Loader=yaml.BaseLoader) or [] for line in _flat(node)]
    return [line for line in found if line.text.strip() or line.role not in (WORDS, *ANNOUNCED)]


def _flat(node: Any) -> Iterator[Line]:
    key, inner = _pair(node)
    met = NODE.match(key)
    if key.startswith("/") or not met:
        return
    role, name, facts = met[1], re.sub(r"\\(.)", r"\1", met[2] or ""), met[3]
    below = [line for each in inner for line in _flat(each)] if isinstance(inner, list) else (
        [Line(WORDS, inner)] if inner else [])
    words = " ".join(line.text for line in below)
    off = "[disabled]" in facts
    if role == WORDS:
        yield from below
    elif role in BOXES:
        yield Line(role, name, _held(inner), off)
    elif role in READ_WHOLE:
        checks = role in ("checkbox", "switch", "radio")
        yield Line(role, name or words, off=off, on="[checked]" in facts if checks else None)
        if role == "heading":
            yield from (line for line in below if line.role in ("button", "link"))
    elif role in ANNOUNCED:
        yield Line(role, words or name)
        yield from (line for line in below if line.role in (*BOXES, *READ_WHOLE))
    else:
        yield from below


def _pair(node: Any) -> tuple[str, Any]:
    pairs: Any = node.items() if isinstance(node, dict) else ((node, ""),)
    return next(iter(pairs))


def _held(inner: Any) -> str:
    if not isinstance(inner, list):
        return inner
    for node in inner:
        key, text = _pair(node)
        if key == WORDS:
            return text
        if key.startswith("option ") and "[selected]" in key:
            met = NODE.match(key)
            return met[2] if met else ""
    return ""


def until(window: Window, seconds: float) -> Iterator[Shown]:
    """The page again and again while time is left, and always at least once."""
    ends = time.monotonic() + seconds
    while True:
        yield window.read()
        if time.monotonic() >= ends:
            return
        window.wait(0.05)
