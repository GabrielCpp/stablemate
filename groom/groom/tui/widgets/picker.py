from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option


class Picker(ModalScreen["str | None"]):
    DEFAULT_CSS = """
    Picker { align: center middle; }
    Picker > Vertical { width: 60%; height: auto; max-height: 80%; border: round $primary; padding: 0 1; background: $surface; }
    Picker OptionList { height: auto; max-height: 16; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, choices: list[tuple[str, str]], chosen: str) -> None:
        super().__init__()
        self._heading = title
        self._names = [name for name, _ in choices]
        self._labels = [label for _, label in choices]
        self._chosen = chosen

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self._heading))
            yield OptionList(*(Option(Text(label), id=str(at)) for at, label in enumerate(self._labels)))

    def on_mount(self) -> None:
        listing = self.query_one(OptionList)
        listing.highlighted = self._names.index(self._chosen) if self._chosen in self._names else 0
        listing.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._names[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)
