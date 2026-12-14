from __future__ import annotations

import asyncio
import time

from rich.syntax import Syntax
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.widgets import Static, Tree
from textual.widgets.tree import TreeNode

from groom.tui.changes import PathNode, cap_note, capped, path_tree
from groom.tui.checkout import Checkout, unread
from groom.tui.clean import clean
from groom.tui.figures import plural
from groom.tui.link import Link, LinkError
from groom.tui.route import route
from groom.tui.subject import Subject
from groom.tui.widgets.checkout_tab import CheckoutTab
from groom.tui.widgets.code import CodeView, highlight_lines

LOADING_TEXT = "Reading the checkout…"
NO_FILES_TEXT = "This checkout has no files."
UNREPORTED_FILES_TEXT = "This sidecar is too old to report a failed read, so it cannot confirm this checkout has no files."
FAILED_FILES_TEXT = "This checkout could not be read. Press R to retry."
STALE_FILES_TEXT = "The last read failed, so this is the list from before it. Press R to retry."
SELECT_TEXT = "Select a file to read it."
LOADING_FILE_TEXT = "Reading {path}…"
EMPTY_FILE_TEXT = "This file is empty."
UNREPORTED_FILE_TEXT = "This sidecar is too old to report a failed read, so it cannot confirm this file is empty."
FAILED_FILE_TEXT = "{path} could not be read. This does not mean the file is empty. Press R to retry."


def lexer_for(lang: str, path: str, content: str) -> str:
    if lang and Syntax(content[:1], lang).lexer is not None:
        return lang
    return Syntax.guess_lexer(path, content)


def build_file(content: str, lang: str, path: str) -> tuple[list[Text], int]:
    shown, total = capped(content)
    return highlight_lines(shown, lexer_for(lang, path, shown)), total


def grow(parent: TreeNode[str], nodes: list[PathNode]) -> None:
    for node in nodes:
        label = Text(clean(node.name))
        if node.is_file:
            parent.add_leaf(label, data=node.path)
        else:
            grow(parent.add(label), node.children)


def walk(node: TreeNode[str]) -> list[TreeNode[str]]:
    return [found for child in node.children for found in (child, *walk(child))]


def folder_of(node: TreeNode[str]) -> tuple[str, ...]:
    parent = node.parent
    return (*(folder_of(parent) if parent is not None else ()), str(node.label))


class FilesTab(CheckoutTab):
    kind = "files"
    what = "file list"
    DEFAULT_CSS = """
    FilesTab { height: auto; }
    FilesTab Tree { height: auto; max-height: 12; }
    FilesTab Static { height: auto; }
    """

    def __init__(self, link: Link, checkout: Checkout) -> None:
        super().__init__(link, checkout)
        self._paths: list[str] = []
        self._path = ""

    def compose_body(self) -> ComposeResult:
        yield Static(id="files-note")
        yield Tree("files", id="files-tree")
        yield Static(id="file-head")
        yield Static(id="file-note")
        yield CodeView(id="file-view")
        yield Static(id="file-cap")

    @property
    def file_tree(self) -> Tree[str]:
        return self.query_one("#files-tree", Tree)

    def focus_list(self) -> None:
        self.file_tree.focus()

    def _say(self, note: str) -> None:
        self.query_one("#files-note", Static).update(Text(note, style="dim"))

    def _show(self, head: str, note: str = "", lines: list[Text] | None = None, cap: str = "") -> None:
        self.query_one("#file-head", Static).update(Text(clean(head), style="bold"))
        self.query_one("#file-note", Static).update(Text(note, style="dim"))
        code = self.query_one("#file-view", CodeView)
        code.display = lines is not None
        if lines is not None:
            code.set_lines(lines)
        self.query_one("#file-cap", Static).update(Text(cap, style="dim"))

    async def clear_reading(self) -> None:
        self.app.workers.cancel_group(self, "file")
        self._paths = []
        self._path = ""
        self.file_tree.clear()
        self.file_tree.show_root = False
        self._say("")
        self._show("")

    async def load(self, subject: Subject, quiet: bool) -> None:
        if not quiet:
            await self.clear_body()
            self._say(LOADING_TEXT)
        body = await self.ask(subject)
        if body is None:
            self._say(STALE_FILES_TEXT if self.read_at else FAILED_FILES_TEXT)
            return
        self.read_at = time.time()
        self.tick()
        paths = [str(path) for path in body.get("paths") or []]
        empty = NO_FILES_TEXT if body.get("reported", True) else UNREPORTED_FILES_TEXT
        self._say("" if paths else empty)
        if paths != self._paths:
            self._plant(paths)
        if self._path:
            self._read(subject, self._path)
        else:
            self._show("", SELECT_TEXT if paths else "")
        self.finish_read()

    def _plant(self, paths: list[str]) -> None:
        open_folders = {folder_of(node) for node in walk(self.file_tree.root) if node.is_expanded}
        self._paths = paths
        self.file_tree.clear()
        grow(self.file_tree.root, path_tree(paths))
        self.file_tree.root.expand()
        for node in walk(self.file_tree.root):
            if node.allow_expand and folder_of(node) in open_folders:
                node.expand()

    @on(Tree.NodeSelected)
    def _selected(self, event: Tree.NodeSelected[str]) -> None:
        path = event.node.data
        if path is None or self.subject is None:
            return
        self._path = path
        self._show(path, LOADING_FILE_TEXT.format(path=clean(path)))
        self._read(self.subject, path)

    def _read(self, subject: Subject, path: str) -> None:
        self.run_worker(self._fetch(subject, path), exclusive=True, group="file", exit_on_error=False)

    async def _fetch(self, subject: Subject, path: str) -> None:
        try:
            body = await self.link.get(route("/file", subject.key, repo=self.checkout.chosen, path=path))
        except LinkError:
            body = {"failed": True}
        if unread(body):
            self._show(path, FAILED_FILE_TEXT.format(path=clean(path)))
            return
        content = clean(body.get("content"))
        if not content:
            self._show(path, EMPTY_FILE_TEXT if body.get("reported", True) else UNREPORTED_FILE_TEXT)
            return
        lang = str(body.get("lang") or "")
        lines, total = await asyncio.to_thread(build_file, content, lang, path)
        head = " · ".join(part for part in (path, plural(total, "line", "lines"), lang) if part)
        self._show(head, lines=lines, cap=cap_note(total))
