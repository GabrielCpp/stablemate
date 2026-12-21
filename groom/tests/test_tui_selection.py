from __future__ import annotations

import subprocess
from typing import Any

import _activity_support as activity_support
import _history_support as history_support
import _overview_support as overview_support
import _pane_support as pane
import _tui_support as support
import pytest
from rich.text import Text
from textual.geometry import Offset
from textual.widgets import DataTable, OptionList

from groom.tui import clipboard
from groom.tui.widgets.code import CodeView
from groom.tui.widgets.lines import MessageEntry
from groom.tui.widgets.reading import ReadingPane


@pytest.fixture(autouse=True)
def _seed() -> None:
    support.seed()


async def _drag_widget(pilot: Any, widget: Any, start: Offset, end: Offset) -> None:
    await pilot.mouse_down(widget, offset=start)
    await pilot.hover(widget, offset=end)
    await pilot.mouse_up(widget, offset=end)
    await pilot.pause()


def test_overview_rich_static_selects_and_copies() -> None:
    async def scenario() -> None:
        link = support.FakeLink()
        link.get_replies = {overview_support.URL: overview_support.overview()}
        async with pane.booted(link) as (app, pilot):
            await pane.open_run(app, pilot, link)
            await support.until(lambda: app.query_one("#overview-top").region.height > 0)
            await pilot.pause()
            top = app.query_one("#overview-top")
            rest = app.query_one("#overview-rest")
            await _drag_widget(pilot, top, Offset(0, 0), Offset(20, 0))
            top_copied = app.clipboard
            assert top_copied.strip()
            strips = top.render_lines(top.region.reset_offset)
            assert any(
                seg.style is not None and seg.style.reverse
                for strip in strips
                for seg in strip
            ) or top.text_selection is not None

            await _drag_widget(pilot, rest, Offset(0, 0), Offset(20, 2))
            rest_copied = app.clipboard
            assert "Models" in rest_copied or "claude-sonnet" in rest_copied or len(rest_copied.strip()) > 3

    pane.run(scenario)


def test_reading_pane_message_entry_selects_and_copies() -> None:
    async def scenario() -> None:
        turn_body = {
            "kind": "turn",
            "head": activity_support.row(activity_support.REVIEW, "review", "done", 300.0, "reading the change"),
            "prompt": "",
            "thinking": "",
            "cut": False,
            "entries": [
                {"kind": "message", "role": "assistant", "text": "Select this exact sentence from the reading pane."},
            ],
        }
        replies = {
            f"{activity_support.URL}?items=20": activity_support.activity(),
            f"{activity_support.URL}/{activity_support.REVIEW}": turn_body,
        }
        link = support.FakeLink()
        link.get_replies = replies
        async with pane.booted(link) as (app, pilot):
            await pane.open_run(app, pilot, link)
            await pilot.press("t")
            await support.until(lambda: len(app.query(MessageEntry)) > 0)
            await pilot.pause()
            entry = app.query(MessageEntry).first()
            reading = app.query_one(ReadingPane)
            assert reading.display
            await _drag_widget(pilot, entry, Offset(0, 0), Offset(30, 1))
            assert "assistant" in app.clipboard or "Select this" in app.clipboard

    pane.run(scenario)


def test_code_view_selects_scrolled_text_and_copies() -> None:
    from textual.app import App, ComposeResult

    from groom.tui.base import GroomBase

    class _CodeApp(GroomBase):
        def compose(self) -> ComposeResult:
            yield CodeView(id="code")

    async def scenario() -> None:
        app = _CodeApp()
        async with app.run_test(size=(40, 10)) as pilot:
            view = app.query_one("#code", CodeView)
            view.set_lines([Text(f"0123456789-row-{idx:02d}-abcdefghij-01234567890123456789") for idx in range(30)])
            await pilot.pause()
            await _drag_widget(pilot, view, Offset(0, 0), Offset(9, 0))
            assert app.clipboard == "0123456789"

            view.scroll_to(x=11, y=10, animate=False, immediate=True)
            await pilot.pause()
            await _drag_widget(pilot, view, Offset(0, 1), Offset(5, 1))
            assert app.clipboard == "row-11"

    assert issubclass(_CodeApp, App)
    pane.run(scenario)


def test_runs_option_list_drag_copies_without_selecting_and_click_still_opens() -> None:
    async def scenario() -> None:
        link = support.FakeLink()
        async with pane.booted(link) as (app, pilot):
            link.push(support.state_frame())
            await support.until(lambda: app.query_one("#runs", OptionList).option_count == 3)
            await pilot.pause()
            runs = app.query_one("#runs", OptionList)
            await _drag_widget(pilot, runs, Offset(0, 0), Offset(12, 0))
            assert app.clipboard.strip()
            assert app.store.selected == ""

            await pilot.click(runs, offset=Offset(2, 1))
            await pilot.pause()
            assert app.store.selected != ""

    pane.run(scenario)


def test_each_click_on_a_timeline_heading_flips_its_fold_once_and_a_drag_leaves_it() -> None:
    async def scenario() -> None:
        link = support.FakeLink()
        activity_support.serve(link)
        async with activity_support.opened(link) as (app, pilot):
            listing = activity_support.tab(app).listing
            await support.until(lambda: listing.region.height > 0)
            await pilot.pause()

            def first_item() -> tuple[int, bool]:
                return next(
                    (at, line.open)
                    for at, line in enumerate(listing.lines_shown)
                    if line.kind == "item" and "first-item" in line.key
                )

            seen = [first_item()[1]]
            for column in (4, 8):
                await pilot.click(listing, offset=Offset(column, first_item()[0] + 1))
                await pilot.pause()
                seen.append(first_item()[1])
            assert seen == [False, True, False]

            row = first_item()[0] + 1
            await _drag_widget(pilot, listing, Offset(2, row), Offset(12, row))
            assert app.clipboard.strip()
            assert first_item()[1] is False

    pane.run(scenario)


def test_history_table_click_chooses_a_row_once_and_a_drag_chooses_none() -> None:
    from textual.app import ComposeResult

    from groom.tui.base import GroomBase
    from groom.tui.widgets.selectable import SelectableDataTable

    chosen: list[int] = []

    class _TableApp(GroomBase):
        def compose(self) -> ComposeResult:
            yield SelectableDataTable(id="table", cursor_type="row")

        def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
            chosen.append(event.cursor_row)

    async def scenario() -> None:
        app = _TableApp()
        async with app.run_test(size=(40, 10)) as pilot:
            table = app.query_one("#table", DataTable)
            table.add_column("run")
            table.add_rows([("first run",), ("second run",)])
            await pilot.pause()
            await _drag_widget(pilot, table, Offset(1, 1), Offset(6, 1))
            assert app.clipboard.strip()
            assert chosen == []
            await pilot.click(table, offset=Offset(2, 1))
            await pilot.pause()
            assert chosen == [0]

    pane.run(scenario)


def test_history_table_selects_and_copies() -> None:
    async def scenario() -> None:
        link = history_support.stock()
        async with history_support.booted(link) as (app, pilot):
            screen = await history_support.opened(app, pilot)
            await pilot.pause()
            table = screen.query_one("#history-table", DataTable)
            await _drag_widget(pilot, table, Offset(0, 1), Offset(20, 1))
            assert app.clipboard.strip()

    pane.run(scenario)


@pytest.mark.parametrize(
    ("platform", "env", "available", "expected_cmd", "expected_ok"),
    [
        ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, {"wl-copy"}, ["wl-copy"], True),
        ("linux", {"DISPLAY": ":0"}, {"xclip"}, ["xclip", "-selection", "clipboard"], True),
        ("linux", {"DISPLAY": ":0"}, {"xsel"}, ["xsel", "--clipboard", "--input"], True),
        ("linux", {}, {"wl-copy", "xclip", "xsel"}, None, False),
        ("darwin", {}, {"pbcopy"}, ["pbcopy"], True),
        ("win32", {}, {"clip"}, ["clip"], True),
    ],
)
def test_clipboard_write_uses_platform_command_without_pipes(
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    env: dict[str, str],
    available: set[str],
    expected_cmd: list[str] | None,
    expected_ok: bool,
) -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_which(name: str) -> str | None:
        return name if name in available else None

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(clipboard.sys, "platform", platform)
    monkeypatch.setattr(clipboard.shutil, "which", fake_which)
    monkeypatch.setattr(clipboard.subprocess, "run", fake_run)
    for key in ("WAYLAND_DISPLAY", "DISPLAY"):
        monkeypatch.delenv(key, raising=False)
    for key, val in env.items():
        monkeypatch.setenv(key, val)

    ok: bool = clipboard.write("hello")
    assert ok is expected_ok
    if expected_cmd is None:
        assert calls == []
    else:
        assert len(calls) == 1
        cmd, kwargs = calls[0]
        assert cmd == expected_cmd
        assert kwargs["input"] == b"hello"
        assert kwargs["stdout"] is subprocess.DEVNULL
        assert kwargs["stderr"] is subprocess.DEVNULL
        assert isinstance(kwargs["timeout"], float)


def test_clipboard_write_returns_false_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        raise OSError("missing")

    monkeypatch.setattr(clipboard.sys, "platform", "darwin")
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: name)
    monkeypatch.setattr(clipboard.subprocess, "run", boom)
    assert clipboard.write("hello") is False
