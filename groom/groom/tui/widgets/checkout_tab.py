from __future__ import annotations

import time

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import Static

from groom.tui.checkout import Checkout, checkout_label, unread
from groom.tui.figures import clock, span
from groom.tui.link import Frame, Link, LinkError
from groom.tui.route import route
from groom.tui.subject import Subject
from groom.tui.widgets.picker import Picker
from groom.tui.widgets.run_tab import RunTab

LOST_TEXT = "The sidecar stopped answering {ago} ago. The run may still be working. This is the {what} from {at}."
LOST_UNREAD_TEXT = "The sidecar stopped answering before a {what} was read."


class CheckoutTab(RunTab):
    settle_s = 1.0
    what = ""

    def __init__(self, link: Link, checkout: Checkout) -> None:
        super().__init__(link)
        self.checkout = checkout
        self.read_at = 0.0
        self._lost_at = 0.0

    def compose(self) -> ComposeResult:
        yield Static(id=f"{self.kind}-repo")
        yield Static(id=f"{self.kind}-read")
        yield from self.compose_body()

    def compose_body(self) -> ComposeResult:
        raise NotImplementedError

    async def clear_reading(self) -> None:
        raise NotImplementedError

    def rev_of(self, subject: Subject) -> object:
        return (subject.workspace_rev, subject.live)

    async def clear_body(self) -> None:
        self.read_at = self._lost_at = 0.0
        self.query_one(f"#{self.kind}-repo", Static).update("")
        self.query_one(f"#{self.kind}-read", Static).update("")
        await self.clear_reading()

    async def ask(self, subject: Subject, **query: str) -> Frame | None:
        while True:
            path = route(f"/{self.kind}", subject.key, repo=self.checkout.chosen, **query)
            try:
                body = await self.link.get(path)
            except LinkError:
                return None
            if unread(body):
                return None
            if self.checkout.named_by(body):
                self.query_one(f"#{self.kind}-repo", Static).update(Text(self.checkout.line(), style="dim"))
                return body

    def pick(self) -> None:
        if len(self.checkout.names) < 2:
            self.app.notify("This run has one checkout.", title="groom")
            return

        def chosen(name: str | None) -> None:
            if name is not None and name != self.checkout.chosen:
                self.checkout.chosen = name
                self.open(quiet=False)

        names = [(name, checkout_label(name)) for name in self.checkout.names]
        self.app.push_screen(Picker("Checkouts of this run", names, self.checkout.chosen), chosen)

    def tick(self) -> None:
        subject = self.subject
        if subject is None:
            return
        now = time.time()
        self._lost_at = (self._lost_at or now) if subject.lost else 0.0
        if self._lost_at and self.read_at:
            line = LOST_TEXT.format(ago=span(now - self._lost_at), what=self.what, at=clock(self.read_at))
        elif self._lost_at:
            line = LOST_UNREAD_TEXT.format(what=self.what)
        elif self.read_at:
            line = f"read {clock(self.read_at)} · {span(now - self.read_at)} ago  (R to read again)"
        else:
            line = ""
        self.query_one(f"#{self.kind}-read", Static).update(Text(line, style="yellow" if self._lost_at else "dim"))
