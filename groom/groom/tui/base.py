from __future__ import annotations

from typing import Any

from textual import events, on
from textual.app import App
from textual.screen import Screen
from textual.widgets import Button

from groom.tui import clipboard, store as client
from groom.tui.link import Frame, Link
from groom.tui.widgets.detail import DetailPane
from groom.tui.widgets.gate import GateBlock


class GroomBase(App[None]):
    link: Link
    store: client.Store

    def copy_to_clipboard(self, text: str) -> None:
        super().copy_to_clipboard(text)
        if not self.is_headless:
            clipboard.write(text)

    def on_text_selected(self, _: events.TextSelected) -> None:
        selected = self.screen.get_selected_text()
        if selected:
            self.copy_to_clipboard(selected)
            self.notify("Copied selection", timeout=2)

    @property
    def main(self) -> Screen[Any]:
        return self.screen_stack[0]

    @property
    def pane(self) -> DetailPane:
        return self.main.query_one(DetailPane)

    async def _render_detail(self) -> None:
        await self.pane.show(self.store)

    async def on_answered(self, frame: Frame) -> None:
        path = client.answered_gate(self.store, frame)
        if not path:
            return
        for block in self.pane.blocks():
            if block.file_path == path and block.answer_box is not None:
                block.answer_box.clear()
        self.notify("Answer sent.", title="groom")

    async def action_focus_answer(self) -> None:
        self.pane.gates.fold(False)
        for block in self.pane.blocks():
            if block.answer_box is not None:
                block.answer_box.focus()
                return
        self.notify("This run has no gate to answer.", title="groom")

    def _focused_block(self) -> GateBlock | None:
        node: Any = self.focused
        while node is not None:
            if isinstance(node, GateBlock):
                return node
            node = node.parent
        blocks = [block for block in self.pane.blocks() if block.answer_box is not None]
        return blocks[0] if blocks else None

    async def action_send_answer(self) -> None:
        block = self._focused_block()
        if block is not None:
            await self.send_answer(block)

    @on(Button.Pressed, ".send")
    async def _send_pressed(self, event: Button.Pressed) -> None:
        parent = event.button.parent
        if isinstance(parent, GateBlock):
            await self.send_answer(parent)

    async def send_answer(self, block: GateBlock) -> None:
        box = block.answer_box
        detail = self.store.detail
        if box is None or detail is None:
            return
        if not box.text.strip():
            self.notify("Write an answer first.", title="groom", severity="warning")
            return
        sent = await self.link.send({
            "cmd": "answer",
            "workflow_id": detail["id"],
            "file_path": block.file_path,
            "answer": box.text,
        })
        if not sent:
            self.notify(
                "Not sent: no connection to groom. Your answer is still in the box.",
                title="groom", severity="error",
            )
