from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Protocol

from groom.options import OPTIONS
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.checkout_tab import CheckoutTab
from groom.tui.widgets.detail import DetailPane
from groom.tui.widgets.diff import DiffTab
from groom.tui.widgets.run_pane import RunPane

NO_RUN_TEXT = "Open a run first."

Command = Callable[[], object]


class CommandHost(Protocol):
    @property
    def pane(self) -> DetailPane: ...
    @property
    def reading_pane(self) -> RunPane: ...
    def action_goto(self, name: str) -> None: ...
    def action_fold_gates(self) -> None: ...
    async def action_focus_answer(self) -> None: ...
    async def action_refresh(self) -> None: ...


class RunCommands:
    def __init__(self, host: CommandHost) -> None:
        self.host = host

    def _opened(self, pane: RunPane, tab: str = "") -> bool:
        if pane.subject is None:
            pane.notify(NO_RUN_TEXT, title="groom")
            return False
        return not tab or pane.tab == tab or pane.show_tab(tab)

    def _show(self, tab: str) -> None:
        self._opened(self.host.reading_pane, tab)

    def _on_activity(self, act: Callable[[ActivityTab], object]) -> None:
        pane = self.host.reading_pane
        if self._opened(pane, "activity"):
            pane.activity_tab.when_read(partial(act, pane.activity_tab))

    def _on_timeline(self, act: Callable[[ActivityTab], object]) -> None:
        def unfolded(tab: ActivityTab) -> None:
            if tab.raw:
                tab.action_toggle_raw()
            act(tab)

        self._on_activity(unfolded)

    async def _answer(self) -> None:
        self.host.action_goto("runs")
        if self._opened(self.host.pane):
            await self.host.action_focus_answer()

    def _fold_gates(self) -> None:
        self.host.action_goto("runs")
        if self._opened(self.host.pane):
            self.host.action_fold_gates()

    def _read_again(self) -> None:
        pane = self.host.reading_pane
        if self._opened(pane):
            pane.read_again()

    def _switch_diff(self) -> None:
        pane = self.host.reading_pane
        if self._opened(pane, "diff"):
            pane.query_one(DiffTab).action_switch_view()

    def _pick_checkout(self) -> None:
        pane = self.host.reading_pane
        tab = pane.open_run_tab
        if isinstance(tab, CheckoutTab) or self._opened(pane, "diff"):
            shown = pane.query_one(f"#{pane.tab}-tab", CheckoutTab)
            shown.when_read(shown.pick)

    def handlers(self) -> dict[str, Command]:
        on = self._on_timeline
        return {
            "rescan": self.host.action_refresh,
            "answer": self._answer,
            "fold-gates": self._fold_gates,
            "read-again": self._read_again,
            "problems": partial(on, lambda tab: tab.problems(True)),
            "next-problem": partial(on, ActivityTab.action_next_problem),
            "search": partial(on, ActivityTab.action_search),
            "work-item": partial(on, ActivityTab.action_pick_item),
            "steps": partial(on, ActivityTab.action_toggle_steps),
            "logs": partial(on, ActivityTab.action_toggle_logs),
            "clear-filters": partial(on, ActivityTab.action_clear_filters),
            "live": partial(on, ActivityTab.action_back_to_live),
            "raw": partial(self._on_activity, ActivityTab.action_toggle_raw),
            "diff-view": self._switch_diff,
            "checkout": self._pick_checkout,
        }

    def listed(self) -> list[tuple[str, str, Command]]:
        handlers = self.handlers()
        screens = [(f"Open {one.label}", "screen", partial(self.host.action_goto, one.id)) for one in OPTIONS.screens]
        tabs = [(f"Show {one.label} tab", "tab", partial(self._show, one.id)) for one in OPTIONS.tabs]
        return [*screens, *tabs, *((one.label, "action", handlers[one.id]) for one in OPTIONS.actions)]
