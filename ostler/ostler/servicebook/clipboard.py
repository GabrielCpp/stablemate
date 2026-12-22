"""What a person pastes, and what an action leaves on their clipboard."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.servicebook.browsing import Open
from ostler.servicebook.case_parts import Row
from ostler.servicebook.effects import Shows
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import filled, goes_by
from ostler.servicebook.values import Mismatch, short

ALLOWED = ["clipboard-read", "clipboard-write"]
OFFERED = "() => Boolean(navigator.clipboard)"
READ = "() => navigator.clipboard.readText()"
WRITE = """([text, html]) => html
  ? navigator.clipboard.write([new ClipboardItem({
      "text/html": new Blob([text], {type: "text/html"}),
      "text/plain": new Blob([new DOMParser().parseFromString(text, "text/html").body.textContent], {type: "text/plain"}),
    })])
  : navigator.clipboard.writeText(text)"""


def reach(page: Any) -> None:
    page.context.grant_permissions(ALLOWED)
    page.bring_to_front()
    if not page.evaluate(OFFERED):
        raise BookError(f"{page.url} has no clipboard: a browser gives one to an https page or to localhost only")


def put(page: Any, text: str, html: bool = False) -> None:
    reach(page)
    page.evaluate(WRITE, [text, html])


class OfPage:
    """The clipboard of the browser a page is open in."""

    def __init__(self) -> None:
        self.sent: Mapping[str, Any] | None = None

    def write(self, window: Open, text: str) -> None:
        put(window.page, text)

    def read(self, window: Open) -> str:
        reach(window.page)
        return str(window.page.evaluate(READ))

    def ready(self, window: Open, rows: list[Row], sends: Mapping[str, Any]) -> None:
        """Empties the clipboard before an action that may copy, so what is read after it is what the action left."""
        self.sent = None
        if any(isinstance(row.out[0], Shows) and row.out[0].copied is not None for row in rows):
            self.write(window, "")
            self.sent = sends

    def hold(self, window: Open, case: Shows, raw: Mapping[str, Any]) -> None:
        if case.copied is None:
            return
        if self.sent is None:
            raise BookError(f"{case} states copied outside an action, and a screen that opens copies nothing")
        wanted, text = filled(case.copied, {**raw, **self.sent}), self.read(window)
        if not goes_by(wanted, text):
            raise Mismatch(f'copies "{short(wanted)}"', f'left "{short(text)}" on the clipboard' if text else "left the clipboard empty")


class OfDesktop(OfPage):
    """The clipboard of the session a desktop app runs in."""

    def write(self, window: Open, text: str) -> None:
        window.page.opened_session().copy(text)

    def read(self, window: Open) -> str:
        return str(window.page.opened_session().copied())
