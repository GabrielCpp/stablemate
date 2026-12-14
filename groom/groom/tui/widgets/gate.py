from __future__ import annotations

import time
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Button, Markdown, Static, TextArea

from groom.tui.clean import clean
from groom.tui.figures import plural, span
from groom.tui.link import Frame

MACHINE_TEXT = "Waiting for a machine result."


class GateBlock(Vertical):
    def __init__(self, gate: Frame) -> None:
        super().__init__()
        self.file_path = str(gate.get("file_path") or "")
        self.machine = gate.get("kind") == "machine"
        self._question = clean(gate.get("question"))

    def compose(self) -> ComposeResult:
        yield Static(Text(clean(self.file_path)), classes="gate-path")
        yield Markdown(self._question, classes="question")
        if self.machine:
            yield Static(MACHINE_TEXT, classes="machine")
        else:
            yield TextArea(classes="answer")
            yield Button("Send (ctrl+s)", classes="send")

    async def update_gate(self, gate: Frame) -> None:
        question = clean(gate.get("question"))
        if question != self._question:
            self._question = question
            await self.query_one(Markdown).update(question)

    @property
    def answer_box(self) -> TextArea | None:
        boxes = self.query(TextArea)
        return boxes.first() if boxes else None


def lead_text(wanted: list[Frame], detail: Frame, folded: bool) -> Text:
    waits_on_operator = any(gate.get("kind") != "machine" for gate in wanted)
    parts = ["Waiting on you" if waits_on_operator else "Waiting on a machine result"]
    running = detail.get("running") or {}
    if running.get("node"):
        parts.append(clean(running["node"]))
    if running.get("since_ts"):
        parts.append(span(time.time() - float(running["since_ts"])))
    text = Text(" · ".join(parts), style="bold yellow")
    if folded:
        lines = clean(wanted[0].get("question")).strip().splitlines()
        text.append(f"  {plural(len(wanted), 'gate', 'gates')} open", style="bold")
        text.append("  " + (lines[0] if lines else ""), style="dim")
    text.append("  (g to show)" if folded else "  (g to fold)", style="dim")
    return text


class GateStrip(Vertical):
    def __init__(self) -> None:
        super().__init__(id="gate-strip")
        self.folded = False
        self._run = ""
        self._wanted: list[Frame] = []
        self._detail: Frame = {}
        self._drafts: dict[tuple[str, str], str] = {}

    def compose(self) -> ComposeResult:
        yield Static(id="gate-lead")
        yield Vertical(id="gates")

    def on_mount(self) -> None:
        self.display = False

    def blocks(self) -> list[GateBlock]:
        return list(self.query(GateBlock))

    def _hold(self) -> None:
        for block in self.blocks():
            self._drafts.pop((self._run, block.file_path), None)
            if block.answer_box is not None and block.answer_box.text:
                self._drafts[self._run, block.file_path] = block.answer_box.text

    async def clear(self) -> None:
        self._hold()
        self._wanted = []
        self.folded = False
        self.display = False
        await self.query_one("#gates", Vertical).remove_children()

    def fold(self, folded: bool) -> None:
        self.folded = folded
        self.query_one("#gates", Vertical).display = not folded
        self.retitle()

    def retitle(self) -> None:
        if self._wanted:
            self.query_one("#gate-lead", Static).update(lead_text(self._wanted, self._detail, self.folded))

    async def show(self, run: str, detail: Frame) -> None:
        wanted = list(detail.get("gates") or [])
        self._run, self._detail, self._wanted = run, detail, wanted
        self.display = bool(wanted)
        container = self.query_one("#gates", Vertical)
        paths = {str(gate.get("file_path") or "") for gate in wanted}
        self._drafts = {key: text for key, text in self._drafts.items() if key[0] != run or key[1] in paths}
        existing = {block.file_path: block for block in self.blocks()}
        for path, block in existing.items():
            if path not in paths:
                await block.remove()
        for gate in wanted:
            path = str(gate.get("file_path") or "")
            if path in existing:
                await existing[path].update_gate(gate)
                continue
            block = GateBlock(gate)
            await container.mount(block)
            draft = self._drafts.pop((run, path), "")
            if draft and block.answer_box is not None:
                block.answer_box.load_text(draft)
        self.fold(self.folded)
