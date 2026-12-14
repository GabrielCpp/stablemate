from __future__ import annotations

from textual import on
from textual.containers import VerticalScroll
from textual.widgets import Static

from groom.tui.link import Link
from groom.tui.subject import Subject
from groom.tui.tabs import label_of, problem_count, tabs_text
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.run_tab import RunTab

TAB_MISSING_TEXT = "This run has no {tab} to show."


class RunPane(VerticalScroll):
    def __init__(self, link: Link, pane_id: str) -> None:
        super().__init__(id=pane_id)
        self.link = link
        self.tab = ""
        self.subject: Subject | None = None
        self.offered: tuple[str, ...] = ()

    @property
    def activity_tab(self) -> ActivityTab:
        return self.query_one(ActivityTab)

    @property
    def run_tabs(self) -> dict[str, RunTab]:
        return {tab.kind: tab for tab in self.query(RunTab)}

    @property
    def open_run_tab(self) -> RunTab | None:
        return self.run_tabs.get(self.tab)

    def counts(self, subject: Subject) -> dict:
        timeline = self.activity_tab.timeline
        return problem_count(timeline.problems if timeline is not None else self.query_one(OverviewTab).problems)

    def retab(self) -> None:
        if self.subject is not None:
            self.query_one("#tabs", Static).update(tabs_text(self.tab, self.offered, self.counts(self.subject)))

    def apply(self, tab: str) -> None:
        for name, held in self.run_tabs.items():
            held.display = tab == name
        if not tab:
            self.query_one("#tabs", Static).update("")

    async def forget_tabs(self) -> None:
        self.tab = ""
        self.subject = None
        self.offered = ()
        self.apply("")
        for tab in self.run_tabs.values():
            await tab.forget()

    def follow(self, subject: Subject, offered: tuple[str, ...]) -> None:
        self.subject, self.offered = subject, offered
        if self.tab not in offered:
            self.tab = "overview"
        self.apply(self.tab)
        self.retab()
        tab = self.open_run_tab
        if tab is not None:
            tab.follow(subject)
            tab.tick()

    def show_tab(self, tab: str) -> bool:
        if self.subject is None:
            self.tab = tab
            return True
        if tab not in self.offered:
            self.notify(TAB_MISSING_TEXT.format(tab=label_of(tab)), title="groom", severity="warning")
            return False
        again = self.tab == tab
        self.tab = tab
        self.follow(self.subject, self.offered)
        if again:
            self.read_again()
        self.focus_tab()
        return True

    def read_again(self) -> None:
        tab = self.open_run_tab
        if tab is not None:
            tab.open(quiet=True)

    def focus_tab(self) -> None:
        tab = self.open_run_tab
        if tab is not None:
            tab.focus_list()

    def toggle_problems(self) -> None:
        tab = self.activity_tab
        on = not (self.tab == tab.kind and tab.filters.problems)
        if self.tab == tab.kind or self.show_tab(tab.kind):
            tab.problems(on)

    def summary_changed(self, run_id: str) -> None:
        tab = self.query_one(OverviewTab)
        if tab.subject is not None and tab.subject.run_id == run_id:
            tab.open(quiet=True)

    @on(RunTab.Loaded)
    def _loaded(self) -> None:
        self.retab()

    @on(OverviewTab.Moment)
    def _open_moment(self, event: OverviewTab.Moment) -> None:
        event.stop()
        self.show_tab("activity")
        self.activity_tab.aim(event.key)
