from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Select, Static

from groom.tui.dispatch import RUN_ID_LABEL, RUN_IN_LABEL, Field, coerce, fields, label_text, missing
from groom.tui.link import Frame

Send = Callable[[dict[str, object], str, str], Awaitable[bool]]


class EnqueueForm(ModalScreen[None]):
    DEFAULT_CSS = """
    EnqueueForm { align: center middle; }
    EnqueueForm > Vertical { width: 70; height: auto; max-height: 90%; border: round $primary; padding: 1 2; background: $surface; }
    EnqueueForm VerticalScroll { height: auto; max-height: 24; }
    EnqueueForm .enqueue-label { height: auto; margin-top: 1; }
    EnqueueForm Horizontal { height: auto; margin-top: 1; }
    EnqueueForm Button { margin-right: 2; }
    """
    BINDINGS = [
        Binding("ctrl+s", "submit", "Enqueue"),
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(self, queue: str, params: list[Frame], send: Send, default_launch_dir: str = "") -> None:
        super().__init__()
        self.queue = queue
        self.form: list[Field] = fields(params)
        self.send = send
        self.default_launch_dir = default_launch_dir or str(Path.cwd())
        self.sending = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(f"Enqueue on {self.queue}", style="bold"))
            with VerticalScroll():
                for index, field in enumerate(self.form):
                    yield Static(Text(label_text(field)), classes="enqueue-label")
                    yield self._control(index, field)
                yield Static(Text(RUN_IN_LABEL), classes="enqueue-label")
                yield Input(value=self.default_launch_dir, id="enqueue-dir")
                yield Static(Text(RUN_ID_LABEL), classes="enqueue-label")
                yield Input(placeholder="generated when empty", id="enqueue-run-id")
            with Horizontal():
                yield Button("Enqueue", id="enqueue-send", variant="primary")
                yield Button("Cancel", id="enqueue-cancel")
            yield Static(Text("ctrl+s enqueue · escape cancel", style="dim"))

    def _control(self, index: int, field: Field) -> Input | Select[str] | Checkbox:
        if field.kind == "boolean":
            return Checkbox(value=field.default_bool, id=f"enqueue-{index}")
        if not field.select:
            return Input(value=field.default, id=f"enqueue-{index}")
        options = [(Text(option), option) for option in field.options]
        if field.default in field.options:
            return Select(options, allow_blank=False, value=field.default, id=f"enqueue-{index}")
        prompt = "no workspaces configured" if field.name == "workspace" and not options else "select…"
        return Select(options, prompt=prompt, id=f"enqueue-{index}")

    def on_mount(self) -> None:
        if self.form:
            self.query_one("#enqueue-0").focus()

    def _values(self) -> dict[str, str | bool]:
        values: dict[str, str | bool] = {}
        for index, field in enumerate(self.form):
            control = self.query_one(f"#enqueue-{index}")
            value = control.value if isinstance(control, Input | Select | Checkbox) else ""
            values[field.name] = value if isinstance(value, str | bool) else ""
        return values

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_submit(self) -> None:
        if self.sending:
            return
        values = self._values()
        empty = missing(self.form, values)
        if empty is not None:
            self.app.notify(f"{empty.label} is required.", title="groom", severity="warning", markup=False)
            self.query_one(f"#enqueue-{self.form.index(empty)}").focus()
            return
        directory = self.query_one("#enqueue-dir", Input)
        if not directory.value.strip():
            self.app.notify("Run in is required.", title="groom", severity="warning", markup=False)
            directory.focus()
            return
        params, invalid = coerce(self.form, values)
        if invalid is not None:
            self.app.notify(invalid, title="groom", severity="warning", markup=False)
            return
        run_id = self.query_one("#enqueue-run-id", Input).value.strip()
        self.sending = True
        self.run_worker(self._send(params, directory.value.strip(), run_id), exit_on_error=False)

    async def _send(self, params: dict[str, object], directory: str, run_id: str) -> None:
        accepted = await self.send(params, directory, run_id)
        self.sending = False
        if accepted and self.is_attached:
            self.dismiss(None)

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_submit()

    @on(Button.Pressed, "#enqueue-send")
    def _send_pressed(self) -> None:
        self.action_submit()

    @on(Button.Pressed, "#enqueue-cancel")
    def _cancel_pressed(self) -> None:
        self.action_cancel()


AddSend = Callable[[str], Awaitable[bool]]


class AddWorkflowForm(ModalScreen[None]):
    DEFAULT_CSS = """
    AddWorkflowForm { align: center middle; }
    AddWorkflowForm > Vertical { width: 70; height: auto; border: round $primary; padding: 1 2; background: $surface; }
    AddWorkflowForm .enqueue-label { height: auto; margin-top: 1; }
    AddWorkflowForm Horizontal { height: auto; margin-top: 1; }
    AddWorkflowForm Button { margin-right: 2; }
    """
    BINDINGS = [
        Binding("ctrl+s", "submit", "Add"),
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(self, send: AddSend) -> None:
        super().__init__()
        self.send = send
        self.sending = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text("Add external workflow", style="bold"))
            yield Static(Text("Workflow executable *"), classes="enqueue-label")
            yield Input(placeholder="/path/to/my-workflow", id="add-workflow-path")
            with Horizontal():
                yield Button("Add", id="add-workflow-send", variant="primary")
                yield Button("Cancel", id="add-workflow-cancel")
            yield Static(Text("ctrl+s add · escape cancel", style="dim"))

    def on_mount(self) -> None:
        self.query_one("#add-workflow-path", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_submit(self) -> None:
        if self.sending:
            return
        field = self.query_one("#add-workflow-path", Input)
        raw = field.value.strip()
        if not raw:
            self.app.notify("Workflow executable is required.", title="groom", severity="warning", markup=False)
            field.focus()
            return
        self.sending = True
        self.run_worker(self._send(raw), exit_on_error=False)

    async def _send(self, raw: str) -> None:
        accepted = await self.send(raw)
        self.sending = False
        if accepted and self.is_attached:
            self.dismiss(None)

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_submit()

    @on(Button.Pressed, "#add-workflow-send")
    def _send_pressed(self) -> None:
        self.action_submit()

    @on(Button.Pressed, "#add-workflow-cancel")
    def _cancel_pressed(self) -> None:
        self.action_cancel()
