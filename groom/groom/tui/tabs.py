from __future__ import annotations

from rich.text import Text

from groom.options import OPTIONS
from groom.tui.figures import plural
from groom.tui.subject import Subject

TAB_KEYS = {"overview": "o", "activity": "t", "files": "f", "diff": "d"}
TABS = tuple((tab.id, tab.label, TAB_KEYS[tab.id]) for tab in OPTIONS.tabs)
CHECKOUT_TABS = ("files", "diff")
ENDED_TABS = tuple(name for name, _, _ in TABS if name not in CHECKOUT_TABS)


def label_of(tab: str) -> str:
    return next(label for name, label, _ in TABS if name == tab)


def tabs_for(subject: Subject, kept: bool) -> tuple[str, ...]:
    reads = subject.live or (subject.lost and kept)
    return tuple(name for name, _, _ in TABS if reads or name not in CHECKOUT_TABS)


def tabs_text(active: str, offered: tuple[str, ...], counts: dict[str, Text]) -> Text:
    text = Text()
    for name, label, key in TABS:
        if name not in offered:
            continue
        chosen = name == active
        text.append(f"[{label}]" if chosen else f" {label} ", style="bold reverse" if chosen else "dim")
        if name in counts:
            text.append(" ")
            text.append_text(counts[name])
        text.append(f" ({key})  ", style="dim")
    return text


def problem_count(problems: int) -> dict[str, Text]:
    return {"activity": Text(plural(problems, "problem", "problems"), style="yellow")} if problems else {}


def diff_count(subject: Subject, size: tuple[int, int] | None) -> dict[str, Text]:
    if size is None:
        return {}
    if subject.lost:
        return {"diff": Text("stale", style="yellow")}
    added, deleted = size
    return {"diff": Text.assemble((f"+{added}", "green"), " ", (f"-{deleted}", "red"))}
