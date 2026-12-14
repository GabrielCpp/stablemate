from __future__ import annotations

import time

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from groom.tui.checkout import Checkout, checkout_label, unread
from groom.tui.figures import clock, span
from groom.tui.link import Frame, Link, LinkError
from groom.tui.route import route
from groom.tui.subject import Subject
from groom.tui.widgets.run_tab import RunTab

LOST_TEXT = "The sidecar stopped answering {ago} ago. The run may still be working. This is the {what} from {at}."
LOST_UNREAD_TEXT = "The sidecar stopped answering before a {what} was read."


class CheckoutPicker(ModalScreen["str | None"]):
    DEFAULT_CSS = """
    CheckoutPicker { align: center middle; }
    CheckoutPicker > Vertical { width: 60%; height: auto; max-height: 80%; border: round $primary; padding: 0 1; background: $surface; }
    CheckoutPicker OptionList { height: auto; max-height: 16; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, checkout: Checkout) -> None:
        super().__init__()
        self._checkout = checkout

    def compose(self) -> ComposeResult:
        names = self._checkout.names
        with Vertical():
            yield Static("Checkouts of this run")
            yield OptionList(*(Option(Text(checkout_label(name)), id=str(at)) for at, name in enumerate(names)))

    def on_mount(self) -> None:
        listing = self.query_one(OptionList)
        listing.highlighted = self._checkout.names.index(self._checkout.chosen)
        listing.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._checkout.names[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)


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

        self.app.push_screen(CheckoutPicker(self.checkout), chosen)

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
