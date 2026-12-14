from __future__ import annotations

from textual.app import ComposeResult
from textual.widgets import Static

from groom.tui.link import Frame, Link
from groom.tui.history import ended_subject
from groom.tui.tabs import ENDED_TABS
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.head import activity_text, head_text
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.run_pane import RunPane


class EndedPane(RunPane):
    DEFAULT_CSS = """
    EndedPane { width: 1fr; padding: 0 1; }
    EndedPane > Static { height: auto; }
    """

    def __init__(self, link: Link) -> None:
        super().__init__(link, "ended")

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield Static(id="activity")
        yield Static(id="tabs")
        yield OverviewTab(self.link)
        yield ActivityTab(self.link)

    def on_mount(self) -> None:
        self.apply("")
        self.set_interval(1.0, self._tick)

    def _tick(self) -> None:
        tab = self.open_run_tab
        if self.subject is not None and tab is not None:
            tab.tick()

    async def show(self, run: Frame) -> None:
        subject = ended_subject(run)
        if self.subject is not None and self.subject.key != subject.key:
            await self.forget_tabs()
        self.query_one("#head", Static).update(head_text(subject.row, subject.detail))
        self.query_one("#activity", Static).update(activity_text(subject.detail))
        self.follow(subject, ENDED_TABS)
