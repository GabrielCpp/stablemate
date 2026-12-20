from __future__ import annotations

import asyncio
import time

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from groom.tui.branch import start_problem, unchanged
from groom.tui.changes import DiffFile, cap_note, capped, split_diff
from groom.tui.checkout import Checkout
from groom.tui.clean import clean
from groom.tui.link import Frame, Link
from groom.tui.subject import Subject
from groom.tui.widgets.checkout_tab import CheckoutTab
from groom.tui.widgets.code import CodeView, highlight_lines
from groom.tui.widgets.selectable import SelectableOptionList

READING_TEXT = {"": "Reading the diff…", "branch": "Reading the change since the branch started…"}
FAILED_TEXT = {
    "": "This diff could not be read. This does not mean there are no changes. Press R to retry.",
    "branch": "This view could not be read. This does not mean there is no change. Press R to retry.",
}
STALE_TEXT = "The last read failed, so this is the diff from before it. Press R to retry."
VIEW_LABELS = (("", "Uncommitted"), ("branch", "Since branch start"))
NO_CHANGES_TEXT = "There are no uncommitted changes in this checkout."
UNREPORTED_TEXT = "This sidecar is too old to report a failed read, so it cannot confirm there are no changes."
UNTRACKED_ONLY_TEXT = "No tracked file has changed in this checkout."
UNTRACKED_TEXT = "{path} has no diff because git does not track it yet."
LOADING_DIFF_TEXT = "Loading…"


def file_text(file: DiffFile) -> Text:
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(file.path + "  ")
    text.append(f"+{file.added}", style="green")
    text.append(" ")
    text.append(f"-{file.deleted}", style="red")
    return text


def build_diff(text: str) -> tuple[list[Text], int]:
    shown, total = capped(text)
    return highlight_lines(shown, "diff"), total


def untracked_text(path: str) -> Text:
    text = Text(path + "  ", no_wrap=True, overflow="ellipsis")
    text.append("not tracked by git yet", style="dim")
    return text


def views_text(active: str) -> Text:
    text = Text()
    for name, label in VIEW_LABELS:
        text.append(f"[{label}]" if name == active else f" {label} ", style="bold" if name == active else "dim")
    text.append("  (b)", style="dim")
    return text


class DiffTab(CheckoutTab):
    kind = "diff"
    what = "diff"
    DEFAULT_CSS = """
    DiffTab { height: auto; }
    DiffTab OptionList { height: auto; max-height: 10; }
    DiffTab Static { height: auto; }
    """
    BINDINGS = [Binding("b", "switch_view", "Since branch start")]

    def __init__(self, link: Link, checkout: Checkout) -> None:
        super().__init__(link, checkout)
        self.branch_view = ""
        self._files: list[DiffFile] = []
        self._untracked: list[str] = []
        self._path = ""

    def compose_body(self) -> ComposeResult:
        yield Static(id="diff-views")
        yield Static(id="diff-note")
        yield SelectableOptionList(id="diff-files")
        yield Static(id="diff-view-note")
        yield CodeView(id="diff-view")
        yield Static(id="diff-cap")

    @property
    def totals(self) -> tuple[int, int] | None:
        if not self.read_at:
            return None
        return sum(file.added for file in self._files), sum(file.deleted for file in self._files)

    def focus_list(self) -> None:
        self.query_one("#diff-files", OptionList).focus()

    def _say(self, note: str) -> None:
        self.query_one("#diff-note", Static).update(Text(note, style="dim"))

    def action_switch_view(self) -> None:
        self.branch_view = "" if self.branch_view else "branch"
        self.open(quiet=False)

    def _view(self, file: DiffFile | None, note: str = "") -> None:
        self.app.workers.cancel_group(self, "highlight")
        code = self.query_one("#diff-view", CodeView)
        self.query_one("#diff-view-note", Static).update(Text(note, style="dim"))
        if file is None:
            code.display = False
            self.query_one("#diff-cap", Static).update("")
            return
        self.run_worker(self._highlight(file), exclusive=True, group="highlight", exit_on_error=False)

    async def _highlight(self, file: DiffFile) -> None:
        lines, total = await asyncio.to_thread(build_diff, file.text)
        code = self.query_one("#diff-view", CodeView)
        code.set_lines(lines)
        code.display = True
        self.query_one("#diff-view-note", Static).update("")
        self.query_one("#diff-cap", Static).update(Text(cap_note(total), style="dim"))

    async def clear_reading(self) -> None:
        self._files = []
        self._untracked = []
        self._path = ""
        self.query_one("#diff-files", OptionList).clear_options()
        self._say("")
        self._view(None)

    async def forget(self) -> None:
        self.branch_view = ""
        await super().forget()

    async def load(self, subject: Subject, quiet: bool) -> None:
        view = self.branch_view
        self.query_one("#diff-views", Static).update(views_text(view))
        if not quiet:
            await self.clear_body()
            self._say(READING_TEXT[view])
        body = await self.ask(subject, **({"view": view} if view else {}))
        if body is None:
            self._say(STALE_TEXT if self.read_at else FAILED_TEXT[view])
            return
        problem = start_problem(body) if view else ""
        if problem:
            await self.clear_reading()
            self._say(problem)
            return
        self.read_at = time.time()
        self._fill(body, view)
        self.tick()
        self.finish_read()

    def _fill(self, body: Frame, view: str) -> None:
        files = split_diff(clean(body.get("diff")))
        untracked = [] if view else [clean(path) for path in body.get("untracked") or []]
        same = files == self._files and untracked == self._untracked and bool(files or untracked)
        self._files, self._untracked = files, untracked
        self._say(self._empty_note(body, view))
        if same:
            return
        keep = self._path
        listing = self.query_one("#diff-files", OptionList)
        listing.clear_options()
        rows = [file_text(file) for file in files] + [untracked_text(path) for path in untracked]
        listing.add_options([Option(row, id=str(at)) for at, row in enumerate(rows)])
        paths = [file.path for file in files] + untracked
        if paths:
            listing.highlighted = paths.index(keep) if keep in paths else 0
        else:
            self._view(None)

    def _empty_note(self, body: Frame, view: str) -> str:
        if self._files:
            return ""
        if not body.get("reported", True):
            return UNREPORTED_TEXT
        if view:
            return unchanged(body)
        return UNTRACKED_ONLY_TEXT if self._untracked else NO_CHANGES_TEXT

    @on(OptionList.OptionHighlighted, "#diff-files")
    def _highlighted(self, event: OptionList.OptionHighlighted) -> None:
        at = event.option_index
        if at < len(self._files):
            self._path = self._files[at].path
            self._view(self._files[at], LOADING_DIFF_TEXT)
        elif at - len(self._files) < len(self._untracked):
            self._path = self._untracked[at - len(self._files)]
            self._view(None, UNTRACKED_TEXT.format(path=self._path))
