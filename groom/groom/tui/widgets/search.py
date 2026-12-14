from __future__ import annotations

from textual.binding import Binding
from textual.message import Message
from textual.widgets import Input


class ActivitySearch(Input):
    BINDINGS = [Binding("escape", "dismiss", "Clear", show=False)]

    class Left(Message):
        pass

    def __init__(self) -> None:
        super().__init__(placeholder="Search the transcripts of this run", id="activity-search")
        self.display = False

    def reveal(self) -> None:
        self.display = True
        self.focus()

    def hide(self) -> None:
        with self.prevent(Input.Changed):
            self.value = ""
        self.display = False

    def action_dismiss(self) -> None:
        self.value = ""
        self.display = False
        self.post_message(self.Left())

    async def action_submit(self) -> None:
        self.post_message(self.Left())
