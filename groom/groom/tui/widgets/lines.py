from __future__ import annotations

from collections.abc import Callable

from rich.console import Group, RenderableType
from rich.markdown import Markdown
from rich.text import Text
from textual.markup import escape
from textual.widgets import Button, Collapsible, Static

from groom.tui.activity_rows import LOG_STYLE
from groom.tui.clean import clean
from groom.tui.figures import clock
from groom.tui.link import Frame
from groom.tui.widgets.reconcile import Reconcilable
from groom.tui.widgets.selectable import SelectableStatic


ENTRY_PAGE = 40
EARLIER_KEY = "earlier"


def _prose(text: object) -> RenderableType:
    return Markdown(clean(text), hyperlinks=False)


def _title(text: str, bad: bool = False) -> str:
    shown = escape(text)
    return f"[red]{shown}[/red]" if bad else shown


class DividerEntry(Reconcilable, Static):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        Static.__init__(self, Text(clean(entry.get("label")), style="dim italic"), classes="entry-divider")


class MessageEntry(Reconcilable, SelectableStatic):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        role = Text(clean(entry.get("role")) or "assistant", style="bold dim")
        SelectableStatic.__init__(self, Group(role, _prose(entry.get("text"))), classes="entry-message")


class FoldedMessageEntry(Reconcilable, Collapsible):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        Collapsible.__init__(
            self,
            SelectableStatic(_prose(entry.get("text"))),
            title=_title(clean(entry.get("role")) or "user"),
            collapsed=True,
            classes="entry-message",
        )


class PlainToolEntry(Reconcilable, Static):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        Static.__init__(self, _tool_head(entry), classes="entry-tool")


class ToolEntry(Reconcilable, Collapsible):
    def __init__(self, key: str, entry: Frame, body: str) -> None:
        Reconcilable.__init__(self, key, entry)
        Collapsible.__init__(
            self,
            Static(Text(body)),
            title=_title(_tool_title(entry), bool(entry.get("failed"))),
            collapsed=not entry.get("open"),
            classes="entry-tool",
        )


def _tool_title(entry: Frame) -> str:
    parts = [clean(entry.get(name)) for name in ("name", "summary", "time")]
    return " ".join(part for part in parts if part) + ("  failed" if entry.get("open") else "")


def _tool_head(entry: Frame) -> Text:
    return Text(_tool_title(entry), style="red" if entry.get("failed") else "")


class PlainEntry(Reconcilable, SelectableStatic):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        role = Text(clean(entry["role"]), style="bold dim")
        SelectableStatic.__init__(self, Group(role, Text(clean(entry["text"]), style=entry["style"])), classes="entry-message")


class LogsEntry(Reconcilable, Static):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        text = Text("Logs from this step", style="bold dim")
        if entry["cut"]:
            text.append("\nEarlier lines of this step are not shown.", style="not bold")
        for row in entry["rows"]:
            text.append(f"\n{clock(row['ts'])} {clean(row['level']):<7} ", style="not bold")
            text.append(clean(row["body"]), style=LOG_STYLE.get(str(row["level"]), "not bold not dim"))
        Static.__init__(self, text, classes="entry-message")


class ToolRunEntry(Reconcilable, Collapsible):
    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        self._calls = Static(self._text(entry))
        Collapsible.__init__(self, self._calls, title=_title(entry["label"]), collapsed=True, classes="entry-tool")

    @staticmethod
    def _text(entry: Frame) -> Text:
        return Text("\n".join(_tool_title(call) for call in entry["calls"]))

    async def update_data(self, data: Frame) -> bool:
        self.data = data
        self.title = _title(data["label"])
        self._calls.update(self._text(data))
        return True


class EarlierEntries(Reconcilable, Button):
    DEFAULT_CSS = """
    EarlierEntries { height: 1; min-width: 0; border: none; padding: 0 1; margin: 0; }
    EarlierEntries:focus { text-style: bold reverse; }
    """

    def __init__(self, key: str, entry: Frame) -> None:
        Reconcilable.__init__(self, key, entry)
        Button.__init__(self, self._label(entry), classes="entry-earlier")

    @staticmethod
    def _label(entry: Frame) -> str:
        return f"Show {entry.get('n')} earlier entries ({entry.get('hidden')} hidden)"

    async def update_data(self, data: Frame) -> bool:
        self.data = data
        self.label = self._label(data)
        return True


def tail_entries(keyed: list[tuple[str, Frame]], limit: int) -> tuple[int, list[tuple[str, Frame]]]:
    hidden = max(len(keyed) - limit, 0)
    return hidden, keyed[hidden:]


def windowed(keyed: list[tuple[str, Frame]], limit: int) -> list[tuple[str, Frame]]:
    hidden, shown = tail_entries(keyed, limit)
    if not hidden:
        return shown
    marker = {"kind": "earlier", "n": min(ENTRY_PAGE, hidden), "hidden": hidden}
    return [(EARLIER_KEY, marker), *shown]


BUILDERS: dict[object, Callable[[str, Frame], Static | Collapsible]] = {
    "divider": DividerEntry, "plain": PlainEntry, "logs": LogsEntry, "run": ToolRunEntry,
}


def build_entry(key: str, entry: Frame) -> Static | Collapsible | Button:
    kind = entry.get("kind")
    if kind == "earlier":
        return EarlierEntries(key, entry)
    if kind in BUILDERS:
        return BUILDERS[kind](key, entry)
    if kind == "tool":
        body = "\n\n".join(clean(entry.get(name)) for name in ("detail", "result") if entry.get(name))
        return ToolEntry(key, entry, body) if body else PlainToolEntry(key, entry)
    if entry.get("collapsed"):
        return FoldedMessageEntry(key, entry)
    return MessageEntry(key, entry)


def entry_keys(entries: list[Frame]) -> list[tuple[str, Frame]]:
    return [(str(entry.get("key") or f"#{index}"), entry) for index, entry in enumerate(entries)]
