"""What a reviewer sees in a recording: the running step, the element about to be acted on, and time to follow."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Keyboard, Locator, Page

HOLD_BEFORE_MS = 700
HOLD_AFTER_MS = 400
HOLD_NOTE_MS = 450
FIND_WAIT_MS = 5000
HOST_ID = "ostler-qa-viewing"

LOCATOR_ACTS: dict[str, str] = {
    "click": "Click",
    "dblclick": "Double-click",
    "tap": "Tap",
    "hover": "Point at",
    "fill": "Type {value} into",
    "type": "Type {value} into",
    "press_sequentially": "Type {value} into",
    "press": "Press {value} on",
    "clear": "Clear",
    "check": "Tick",
    "uncheck": "Untick",
    "set_checked": "Set",
    "select_option": "Choose {value} in",
    "set_input_files": "Attach {value} to",
    "drag_to": "Drag",
}
PAGE_ACTS: tuple[str, ...] = (
    "click", "dblclick", "tap", "hover", "fill", "type", "press", "check", "uncheck",
    "set_checked", "select_option", "set_input_files",
)
KEYBOARD_ACTS: dict[str, str] = {"press": "Press {value}", "type": "Type {value}"}
SCREENSHOTS: tuple[tuple[Any, str], ...] = ((Page, "screenshot"), (Locator, "screenshot"))

OVERLAY_JS = """
(() => {
  if (window.__ostlerQaViewing) return;
  const host = document.createElement('div');
  host.id = '""" + HOST_ID + """';
  host.setAttribute('aria-hidden', 'true');
  host.style.cssText = 'all:initial;position:fixed;top:0;left:0;width:0;height:0;overflow:visible;pointer-events:none;z-index:2147483647';
  const root = host.attachShadow({mode: 'closed'});
  root.innerHTML = `
    <style>
      .box{position:fixed;display:none;box-sizing:border-box;border:3px solid #ff2d78;border-radius:6px;
           box-shadow:0 0 0 4px rgba(255,45,120,.28),0 0 18px 6px rgba(255,45,120,.45);pointer-events:none}
      .bar{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);max-width:86vw;display:none;
           background:rgba(17,24,39,.93);color:#fff;font:15px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;
           padding:9px 16px;border-radius:9px;box-shadow:0 4px 18px rgba(0,0,0,.4);pointer-events:none;text-align:left}
      .step{font-weight:600}
      .note{color:#ffd166;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .note:empty{display:none}
    </style>
    <div class="box"></div>
    <div class="bar"><div class="step"></div><div class="note"></div></div>`;
  const box = root.querySelector('.box');
  const bar = root.querySelector('.bar');
  const step = root.querySelector('.step');
  const note = root.querySelector('.note');
  const attach = () => { if (!host.isConnected) document.documentElement.appendChild(host); };
  const named = (el) => {
    const pick = (text) => (text || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
    const label = el.getAttribute('aria-label')
      || (el.labels && el.labels[0] && el.labels[0].textContent)
      || el.getAttribute('placeholder')
      || el.getAttribute('title')
      || (['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName) ? el.getAttribute('name') : el.innerText)
      || el.getAttribute('name') || el.id || '';
    const role = el.getAttribute('role') || ({A: 'link', BUTTON: 'button', SELECT: 'list', TEXTAREA: 'field',
      INPUT: (['checkbox', 'radio', 'submit', 'button'].includes(el.type) ? (el.type === 'submit' ? 'button' : el.type) : 'field')}[el.tagName] || el.tagName.toLowerCase());
    const text = pick(label);
    return text ? `${role} "${text}"` : role;
  };
  window.__ostlerQaViewing = {
    caption(stepText, noteText) {
      attach();
      step.textContent = stepText || '';
      note.textContent = noteText || '';
      host.dataset.step = stepText || '';
      host.dataset.note = noteText || '';
      bar.style.display = stepText || noteText ? 'block' : 'none';
    },
    mark(el, verb, value, stepText) {
      attach();
      el.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
      const secret = el.tagName === 'INPUT' && el.type === 'password' && verb.startsWith('Type');
      const shown = value === null ? '' : (secret ? '"••••••"' : `"${value}"`);
      const text = `${verb.replace('{value}', shown).replace(/\\s+/g, ' ').trim()} ${named(el)}`;
      const rect = el.getBoundingClientRect();
      box.style.left = `${rect.left - 5}px`;
      box.style.top = `${rect.top - 5}px`;
      box.style.width = `${rect.width + 10}px`;
      box.style.height = `${rect.height + 10}px`;
      box.style.display = 'block';
      const low = rect.bottom > window.innerHeight - 110;
      bar.style.top = low ? '14px' : 'auto';
      bar.style.bottom = low ? 'auto' : '14px';
      host.dataset.bar = low ? 'top' : 'bottom';
      host.dataset.marked = 'yes';
      this.caption(stepText, text);
      return text;
    },
    unmark() { box.style.display = 'none'; host.dataset.marked = ''; },
    hide(hidden) { host.style.display = hidden ? 'none' : ''; },
  };
})();
"""

_STATE: dict[str, Any] = {"viewing": None, "installed": False}


class Viewing:
    """The caption, the mark and the hold of one recorded page."""

    def __init__(
        self,
        page: Any,
        *,
        on_act: Callable[[str], None],
        safe: Callable[[str], str] = lambda text: text,
        hold: bool = True,
    ) -> None:
        self.page = page
        self._on_act = on_act
        self._safe = safe
        self._hold = hold
        self._steps = 0
        self._step = ""
        self._busy = False

    def open(self) -> None:
        """Start marking every act made on this page."""
        install()
        _STATE["viewing"] = self
        self.page.on("load", lambda _page: self.redraw())

    def close(self) -> None:
        if _STATE["viewing"] is self:
            _STATE["viewing"] = None

    def show_step(self, label: str) -> None:
        """Name the step that starts now."""
        self._steps += 1
        self._step = f"Step {self._steps}: {label}"
        self._caption("")
        self._wait(HOLD_NOTE_MS)

    def show_note(self, text: str) -> None:
        """Show one line under the step, such as the page that opened."""
        self._caption(self._safe(text))
        self._wait(HOLD_NOTE_MS)

    def opened(self, url: str) -> None:
        """Say which address the scenario opened, and write it down."""
        described = self._safe(f"Open {url}")
        self.show_note(described)
        self._on_act(described)

    def redraw(self) -> None:
        """Put the caption back on a page that just loaded."""
        if not self._busy:
            self._caption("")

    @contextmanager
    def hidden(self) -> Iterator[None]:
        """Take the caption and the mark off the page while it is photographed."""
        self._call("window.__ostlerQaViewing && window.__ostlerQaViewing.hide(true)")
        try:
            yield
        finally:
            self._call("window.__ostlerQaViewing && window.__ostlerQaViewing.hide(false)")

    def acting(self) -> bool:
        return self._busy

    def act(self, locator: Any, verb: str, value: str | None, run: Callable[[], Any]) -> Any:
        """Show the element, hold, act, hold, and write down what was done."""
        if value == "" and verb.startswith("Type"):
            verb, value = "Clear", None
        self._busy = True
        try:
            described = self._mark(locator, verb, value)
            try:
                result = run()
            except BaseException:
                self._on_act(f"{described} (did not happen)")
                self._unmark()
                raise
            self._on_act(described)
            self._wait(HOLD_AFTER_MS)
            self._unmark()
            return result
        finally:
            self._busy = False

    def keyed(self, verb: str, value: str, run: Callable[[], Any]) -> Any:
        """Show a key press or typed text that goes to whatever holds the focus."""
        described = self._safe(verb.replace("{value}", f'"{value}"'))
        self._busy = True
        try:
            self._caption(described)
            self._wait(HOLD_NOTE_MS)
            result = run()
        finally:
            self._busy = False
        self._on_act(described)
        return result

    def _mark(self, locator: Any, verb: str, value: str | None) -> str:
        shown = None if value is None else self._safe(value)
        fallback = " ".join(verb.replace("{value}", f'"{shown}"' if shown is not None else "").split()) + f" {locator}"
        try:
            target = locator.first
            target.wait_for(state="attached", timeout=FIND_WAIT_MS)
            self.page.evaluate(OVERLAY_JS)
            described = target.evaluate(
                "(el, a) => window.__ostlerQaViewing.mark(el, a.verb, a.value, a.step)",
                {"verb": verb, "value": shown, "step": self._step},
                timeout=FIND_WAIT_MS,
            )
        except PlaywrightError:
            return fallback
        self._wait(HOLD_BEFORE_MS)
        return str(described)

    def _unmark(self) -> None:
        self._call("window.__ostlerQaViewing && window.__ostlerQaViewing.unmark()")

    def _caption(self, note: str) -> None:
        self._call(OVERLAY_JS)
        self._call(
            "(a) => window.__ostlerQaViewing && window.__ostlerQaViewing.caption(a.step, a.note)",
            {"step": self._step, "note": note},
        )

    def _call(self, script: str, argument: Any = None) -> None:
        try:
            if argument is None:
                self.page.evaluate(script)
            else:
                self.page.evaluate(script, argument)
        except PlaywrightError:
            return

    def _wait(self, ms: int) -> None:
        if not self._hold:
            return
        try:
            self.page.wait_for_timeout(ms)
        except PlaywrightError:
            return


def _value_of(verb: str, args: Sequence[Any], kwargs: dict[str, Any]) -> str | None:
    """The text, key, option or file an act carries, as the caption shows it."""
    if "{value}" not in verb:
        return None
    given = args[0] if args else next(iter(kwargs.values()), "")
    if isinstance(given, (list, tuple)):
        return ", ".join(str(item) for item in given)
    if isinstance(given, dict):
        return ", ".join(str(item) for item in given.values())
    return str(given)


def _current(page: Any) -> Viewing | None:
    viewing: Viewing | None = _STATE["viewing"]
    if viewing is None or viewing.acting() or page != viewing.page:
        return None
    return viewing


def _wrap_locator(name: str, verb: str) -> None:
    original = getattr(Locator, name)

    def acted(self: Any, *args: Any, **kwargs: Any) -> Any:
        viewing = _current(self.page)
        if viewing is None:
            return original(self, *args, **kwargs)
        return viewing.act(self, verb, _value_of(verb, args, kwargs), lambda: original(self, *args, **kwargs))

    acted.__name__ = name
    acted.__doc__ = original.__doc__
    setattr(Locator, name, acted)


def _wrap_page(name: str, verb: str) -> None:
    original = getattr(Page, name)

    def acted(self: Any, selector: str, *args: Any, **kwargs: Any) -> Any:
        viewing = _current(self)
        if viewing is None:
            return original(self, selector, *args, **kwargs)
        return viewing.act(
            self.locator(selector), verb, _value_of(verb, args, kwargs),
            lambda: original(self, selector, *args, **kwargs),
        )

    acted.__name__ = name
    acted.__doc__ = original.__doc__
    setattr(Page, name, acted)


def _wrap_keyboard(name: str, verb: str) -> None:
    original = getattr(Keyboard, name)

    def keyed(self: Any, *args: Any, **kwargs: Any) -> Any:
        viewing: Viewing | None = _STATE["viewing"]
        if viewing is None or viewing.acting():
            return original(self, *args, **kwargs)
        return viewing.keyed(verb, _value_of(verb, args, kwargs) or "", lambda: original(self, *args, **kwargs))

    keyed.__name__ = name
    keyed.__doc__ = original.__doc__
    setattr(Keyboard, name, keyed)


def _wrap_screenshot(owner: Any, name: str) -> None:
    original = getattr(owner, name)

    def photographed(self: Any, *args: Any, **kwargs: Any) -> Any:
        viewing = _current(self if owner is Page else self.page)
        if viewing is None:
            return original(self, *args, **kwargs)
        with viewing.hidden():
            return original(self, *args, **kwargs)

    photographed.__name__ = name
    photographed.__doc__ = original.__doc__
    setattr(owner, name, photographed)


def install() -> None:
    """Route every act a scenario makes through the page's viewing, once per process."""
    if _STATE["installed"]:
        return
    _STATE["installed"] = True
    for name in PAGE_ACTS:
        _wrap_page(name, LOCATOR_ACTS[name])
    for name, verb in LOCATOR_ACTS.items():
        _wrap_locator(name, verb)
    for name, verb in KEYBOARD_ACTS.items():
        _wrap_keyboard(name, verb)
    for owner, name in SCREENSHOTS:
        _wrap_screenshot(owner, name)
