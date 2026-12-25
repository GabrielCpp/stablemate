from __future__ import annotations

from typing import Any

from ostler import words
from ostler.layered.walking import (
    called,
    fields,
    listed,
    moves,
    name,
    opened,
    reads,
    shows,
)


def screen_listing(ns: dict[str, Any], screens: list[Any], screen: Any) -> tuple[list[str], list[str]]:
    """The lines of one screen, and the changes that no screen reads back."""
    lines = [f"\n{screen.__name__}"]
    bad: list[str] = []
    for value in vars(screen).values():
        if isinstance(value, words.Loads):
            lines.append(f"  opens\n      runs {value.of[0].__name__}")
            lines += [move_line(move) for move in moves(value.of[0], ns)]
    for act in screen.acts:
        lines.append(act_header(ns, screen, act))
        does = as_tuple(act.k.get("does", ()))
        for effect in does:
            if isinstance(effect, type):
                lines.append(f"      runs {effect.__name__}")
            elif isinstance(effect, words.Runs):
                run_lines, unread = run_listing(ns, screens, screen, act, effect)
                lines += run_lines
                bad += unread
            else:
                lines.append(effect_line(ns, screen, effect))
        lines += answer_lines(ns, screen, act)
    return lines, bad


def as_tuple(value: Any) -> tuple[Any, ...]:
    return value if isinstance(value, tuple) else (value,)


def move_line(move: Any) -> str:
    changes = words.many(getattr(move, "changes", ()))
    changed = f": changes {', '.join(called(move.to, c) for c in changes)}" if changes else ""
    return f"        {move.does} {move.to.__name__}{changed}"


def act_header(ns: dict[str, Any], screen: Any, act: Any) -> str:
    source = name(ns, screen, act.of[0]) if act.of[0] is not words.page else "page"
    key = " " + str(act.k["key"]) if "key" in act.k else ""
    return f"  {source} · {act.of[1]}{key}"


def run_listing(
    ns: dict[str, Any], screens: list[Any], screen: Any, act: Any, run: Any
) -> tuple[list[str], list[str]]:
    """One run of an act: its moves, who reads each change back, and what shows at each end."""
    lines = [f"      runs {run.of[0].__name__}"]
    bad: list[str] = []
    for move in moves(run.of[0], ns):
        lines.append(move_line(move))
        changes = words.many(getattr(move, "changes", ()))
        for reader in screens:
            read_lines, unread = read_back(ns, screen, act, run, move, changes, reader)
            lines += read_lines
            bad += unread
    for end in getattr(run.of[0], "results", ()):
        if shown := shows(ns, screen, end):
            lines.append(f"      then {getattr(end, '__name__', end)}: shows {', '.join(shown)}")
    return lines, bad


def read_back(
    ns: dict[str, Any],
    screen: Any,
    act: Any,
    run: Any,
    move: Any,
    changes: tuple[Any, ...],
    reader: Any,
) -> tuple[list[str], list[str]]:
    """When the reader screen sees what the move changed, or why it never does."""
    if not any(id(change.of[0]) in fields(reader.layout) for change in changes):
        return [], []
    if move.to.copy_of or move.to.read_by:
        return [], []
    loads = loads_of(ns, reader, move.to)
    now = reader is screen and reads_again(ns, screen, act, run, move, changes, loads)
    bad: list[str] = []
    if not loads:
        bad.append(unread_change(reader, move, changes))
    elif reader is screen and not now:
        bad.append(
            f"{screen.__name__}: {name(ns, screen, act.of[0])} changes {move.to.__name__} and the page does not read it again"
        )
    moment = read_moment(act, changes) if now else "next time it loads"
    return [f"          read back on {reader.__name__}: {moment}"], bad


def loads_of(ns: dict[str, Any], screen: Any, place: Any) -> list[Any]:
    """The runs that read a place when the screen loads."""
    loaders = [
        value
        for value in vars(screen).values()
        if isinstance(value, words.Loads) and place in reads(value.of[0], ns)
    ]
    return loaders + [run for run in opened(screen) if place in reads(run.of[0], ns)]


def reads_again(
    ns: dict[str, Any],
    screen: Any,
    act: Any,
    run: Any,
    move: Any,
    changes: tuple[Any, ...],
    loads: list[Any],
) -> bool:
    """Whether the screen that acted sees the change before it loads again."""
    return (
        loads_on_answer(act, loads)
        or loads_on_message(screen, loads)
        or run_brings_back(ns, run, move, changes)
    )


def loads_on_answer(act: Any, loads: list[Any]) -> bool:
    return any(load in as_tuple(on) for load in loads for on in (act.k.get("on") or {}).values())


def loads_on_message(screen: Any, loads: list[Any]) -> bool:
    return any(
        load in listed(act)
        for load in loads
        for act in screen.acts
        if type(act.of[0]) is type and issubclass(act.of[0], words.Place) and act.of[1] == "message"
    )


def run_brings_back(ns: dict[str, Any], run: Any, move: Any, changes: tuple[Any, ...]) -> bool:
    return move.to in reads(run.of[0], ns) and any(
        value is change.of[0]
        for end in run.of[0].results
        for value in vars(end).values()
        for change in changes
    )


def unread_change(reader: Any, move: Any, changes: tuple[Any, ...]) -> str:
    shown = next(
        change.of[0].owner.__name__ + "." + change.of[0].name
        for change in changes
        if id(change.of[0]) in fields(reader.layout)
    )
    return (
        f"{reader.__name__} shows {shown}, which {move.__name__} changes in {move.to.__name__}, "
        "and no Loads of the page reads that place"
    )


def read_moment(act: Any, changes: tuple[Any, ...]) -> str:
    does = as_tuple(act.k.get("does", ()))
    set_at_once = any(
        isinstance(effect, words.Sets) and any(effect.of[0] is change.of[0] for change in changes)
        for effect in does
    )
    return "before the save ends" if set_at_once else "when the save ends"


def set_value(effect: Any) -> str:
    to = getattr(effect, "k", {}).get("to")
    return f" to {effect.k['to']!r}" if isinstance(to, (str, bool)) else ""


def effect_line(ns: dict[str, Any], screen: Any, effect: Any) -> str:
    target = name(ns, screen, effect.of[0]) if getattr(effect, "of", None) else ""
    return f"      {type(effect).__name__} {target}{set_value(effect)}"


def answered_target(ns: dict[str, Any], screen: Any, effect: Any) -> str:
    if getattr(effect, "of", None) and not isinstance(effect.of[0], str):
        return name(ns, screen, effect.of[0])
    return effect.of[0] if getattr(effect, "of", None) else type(effect).__name__


def answer_lines(ns: dict[str, Any], screen: Any, act: Any) -> list[str]:
    """What an act does at each end it answers."""
    lines: list[str] = []
    for end, effects in (act.k.get("on") or {}).items():
        said = "; ".join(
            f"{type(effect).__name__} {answered_target(ns, screen, effect)}{set_value(effect)}"
            for effect in as_tuple(effects)
        )
        lines.append(f"      then {getattr(end, '__name__', end)}: {said}")
    return lines
