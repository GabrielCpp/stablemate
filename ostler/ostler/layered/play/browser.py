"""The app's page in a real browser: read as a screen reader reads it, and used as a person uses it."""
from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import yaml

from ostler.layered.play.drawn import WORDS, Line

NODE = re.compile(r'^([\w-]+)(?: "((?:[^"\\]|\\.)*)")?((?: \[[^\]]*\])*)$')
ARROW = re.compile(r"\b(Left|Right|Up|Down)$")
SET = {"checkbox": "[checked]", "switch": "[checked]", "radio": "[checked]", "tab": "[selected]"}
READ_WHOLE = ("heading", "button", "link", "img", "checkbox", "switch", "radio", "progressbar", "tab", "menuitem")
BOXES = ("textbox", "searchbox", "spinbutton", "combobox", "slider", "listbox")
ANNOUNCED = ("alert", "status")
OVER = ("dialog", "alertdialog", "menu")
ON_TOP = ", ".join(["dialog[open]:visible", *(f"[role={role}]:visible" for role in OVER)])
SELECTED = "e => typeof e.value === 'string' ? [e.value, e.selectionStart, e.selectionEnd] : null"
LEAVES = 1.0
PATIENCE = 5.0
SHOWS = ("image", "font", "media")
MEASURED = """() => {
  const paint = new OffscreenCanvas(1, 1).getContext("2d");
  const parts = (c) => {
    if (c.startsWith("rgb")) { const [r, g, b, a = 1] = c.match(/[\\d.]+/g).map(Number); return [r, g, b, Math.round(a * 255)]; }
    paint.clearRect(0, 0, 1, 1); paint.fillStyle = c; paint.fillRect(0, 0, 1, 1);
    return [...paint.getImageData(0, 0, 1, 1).data]; };
  const hex = (c) => { const n = parts(c);
    return n[3] ? "#" + n.slice(0, n[3] < 255 ? 4 : 3).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("") : ""; };
  const endless = document.getAnimations().filter((a) => a.effect?.getComputedTiming().endTime === Infinity);
  endless.forEach((a) => a.cancel());
  const own = (e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data).join("").replace(/\\s+/g, " ").trim();
  const painted = (shadow) => shadow === "none" ? [] : shadow.split(/,(?![^(]*\\))/).filter((one) => hex(one.match(/[a-z]+\\([^)]*\\)/)[0]));
  const out = [];
  for (const e of [document.body, ...document.body.querySelectorAll("*")]) {
    const text = own(e), box = e.getBoundingClientRect(), s = getComputedStyle(e);
    const drawn = hex(s.backgroundColor) || parseFloat(s.borderTopWidth) > 0;
    const rank = /^H([1-6])$/.exec(e.tagName)?.[1] || (e.getAttribute("role") === "heading" && (e.getAttribute("aria-level") || "2"));
    const kept = text || drawn || rank || ["IMG", "INPUT", "SELECT", "TEXTAREA", "SVG", "CANVAS", "VIDEO"].includes(e.tagName.toUpperCase());
    if (!kept || !box.width || !box.height || s.visibility !== "visible" || s.opacity === "0") continue;
    const facts = [text ? JSON.stringify(text.slice(0, 40)) : "a box",
      `at ${Math.round(box.x + scrollX)},${Math.round(box.y + scrollY)} size ${Math.round(box.width)}x${Math.round(box.height)}`];
    if (rank) facts.push(`heading ${rank}`);
    if (text || "value" in e) facts.push(`${s.fontFamily.split(",")[0].replaceAll('"', "")} ${s.fontSize} ${s.fontWeight} ${hex(s.color)}`);
    if (text && parseFloat(s.letterSpacing)) facts.push(`spaced ${s.letterSpacing}`);
    if (hex(s.backgroundColor)) facts.push(`on ${hex(s.backgroundColor)}`);
    if (parseFloat(s.borderTopWidth) > 0) facts.push(`border ${s.borderTopWidth} ${hex(s.borderTopColor)}`);
    if (parseFloat(s.borderTopLeftRadius) > 0) facts.push(`round ${s.borderTopLeftRadius}`);
    for (const one of painted(s.boxShadow)) facts.push(`shadow ${one.trim()}`);
    const blur = /blur\\(([^)]+)\\)/.exec(s.backdropFilter || "")?.[1];
    if (blur) facts.push(`blurs what is behind by ${blur}`);
    out.push(facts.join("  "));
  }
  endless.forEach((a) => a.play());
  return out;
}"""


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

    def use(self, what: str, line: Line, nth: int, behind: int, value: Any) -> None: ...

    def wait(self, seconds: float) -> None: ...


def _safe_label(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-._") or "step"


class Browser:
    """One browser with one page. What the app keeps in the browser stays until it closes."""

    def __init__(self, address: str, *, record_dir: Path | None = None, trace_name: str = "browser") -> None:
        self.address = address.rstrip("/")
        self.shows: set[str] = set()
        self.record_dir = record_dir
        self.trace_name = _safe_label(trace_name)
        self.video_path: Path | None = None
        self.trace_path: Path | None = None
        self.screenshots: list[Path] = []
        self._context: Any = None
        self._shot_index = 0

    def __enter__(self) -> "Browser":
        from playwright.sync_api import sync_playwright

        self.runs = sync_playwright().start()
        self.browser = self.runs.chromium.launch()
        if self.record_dir is not None:
            videos_dir = self.record_dir / "videos"
            videos_dir.mkdir(parents=True, exist_ok=True)
            (self.record_dir / "traces").mkdir(parents=True, exist_ok=True)
            (self.record_dir / "screenshots").mkdir(parents=True, exist_ok=True)
            self._context = self.browser.new_context(record_video_dir=str(videos_dir))
            self._context.tracing.start(screenshots=True, snapshots=True)
        else:
            self._context = self.browser.new_context()
        self.page = self._context.new_page()
        self.page.set_default_timeout(PATIENCE * 1000)
        self.page.on("request", lambda asked: self.shows.add(asked.url) if asked.resource_type in SHOWS else None)
        return self

    def __exit__(self, *_: object) -> None:
        video = self.page.video if self.record_dir is not None else None
        if self.record_dir is not None and self._context is not None:
            trace = self.record_dir / "traces" / f"{self.trace_name}.zip"
            self._context.tracing.stop(path=str(trace))
            if trace.is_file():
                self.trace_path = trace
        if self._context is not None:
            self._context.close()
        if video is not None:
            recorded = Path(video.path())
            if recorded.is_file():
                self.video_path = recorded
        self.browser.close()
        self.runs.stop()

    def screenshot(self, label: str) -> Path | None:
        if self.record_dir is None:
            return None
        shots_dir = self.record_dir / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        self._shot_index += 1
        target = shots_dir / f"{self._shot_index:03d}-{_safe_label(label)}.png"
        self.page.screenshot(path=str(target), full_page=True)
        self.screenshots.append(target)
        return target

    def open(self, path: str) -> None:
        self._try(lambda: self.page.goto(self.address + path, wait_until="commit"), f"{path} does not open")

    def read(self) -> Shown:
        came = urlsplit(self.page.url)
        focus, typed, selected = self._focused()
        body = self._try(lambda: self.page.locator("body").aria_snapshot(), f"{came.path} shows no page")
        return Shown(seen(body), self.page.title(),
                     came.path + (f"?{came.query}" if came.query else ""), focus, typed, selected)

    def _focused(self) -> tuple[Line | None, str | None, tuple[int, int] | None]:
        """What has the focus, and nothing for a control that leaves while it is read."""
        from playwright.sync_api import Error

        focused = self.page.locator(":focus")
        if focused.count() != 1:
            return None, None, None
        try:
            focus = next(iter(seen(focused.aria_snapshot(timeout=LEAVES * 1000))), None)
            typed, start, end = focused.evaluate(SELECTED, timeout=LEAVES * 1000) or (None, None, None)
        except Error:
            return None, None, None
        return focus, typed, None if start is None or end is None else (start, end)

    def use(self, what: str, line: Line, nth: int, behind: int, value: Any) -> None:
        """Uses the line at `nth` among those alike. `behind` counts the ones that a dialog or a menu lies over."""
        role: Any = line.role
        top = self.page.locator(ON_TOP)
        on, at = (top.last, nth) if line.over and top.count() else (self.page, nth + behind)
        found = on.get_by_role(role, name=line.text, exact=True).nth(at)
        acts: dict[str, Callable[[], Any]] = {"type": lambda: found.fill(value), "key": lambda: found.press(ARROW.sub(r"Arrow\1", value))}
        action: Callable[[], Any] = acts.get(what) or found.click
        self._try(action, f"a person cannot {what} {line.role} {line.text!r}")

    def _try(self, does: Callable[[], Any], lost: str) -> Any:
        from playwright.sync_api import Error

        try:
            return does()
        except Error as gone:
            raise Lost(f"{lost}: {gone.message.splitlines()[0]}") from gone

    def wait(self, seconds: float) -> None:
        self.page.wait_for_timeout(seconds * 1000)

    def looks(self, sizes: Iterable[tuple[int, int]], themes: Iterable[Any]) -> Iterator[tuple[bytes, list[str]]]:
        """The picture and the measures of the page at each size and theme, then the page as it was."""
        before = self.page.viewport_size
        for size, theme in product(sizes, themes):
            self.page.set_viewport_size({"width": size[0], "height": size[1]})
            self.page.emulate_media(color_scheme=theme)
            yield self.page.screenshot(full_page=True, animations="disabled"), self.page.evaluate(MEASURED)
        self.page.emulate_media(color_scheme="null")
        if before:
            self.page.set_viewport_size(before)

    def files(self, homes: Iterable[str] = ()) -> Iterator[tuple[str, bytes | None]]:
        """Each picture, font and sound the pages loaded, by its path. One that none of the app's own addresses gives comes without its content."""
        own = [self.address, *homes]
        for address in sorted(self.shows):
            home = next((home for home in own if address.startswith(home + "/")), None)
            if home:
                came = self.page.request.get(address)
                yield address.removeprefix(home), came.body() if came.ok else None
            elif address.startswith("http"):
                yield address, None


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
    if role in OVER:
        yield from (replace(line, over=line.over or below) for line in below)
    elif role == WORDS:
        yield from below
    elif role in BOXES:
        yield Line(role, name, _held(inner), off)
    elif role in READ_WHOLE:
        yield Line(role, name or words, off=off, on=SET[role] in facts if role in SET else None)
        if role == "heading":
            yield from (line for line in below if line.role in ("button", "link"))
    elif role in ANNOUNCED:
        yield Line(role, words or name)
        yield from (line for line in below if line.role in (*BOXES, *READ_WHOLE))
    elif role in ("cell", "columnheader", "rowheader") and name and not below:
        yield Line(WORDS, name)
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
