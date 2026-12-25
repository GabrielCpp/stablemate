from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered import folder, shared_part, unplayed, walking
from ostler.layered.laws_book import (
    half_said_cookies,
    unexplained_free,
    unfillable_places,
    unheard_addresses,
    unopenable_app,
    unrepeatable_moves,
)


KEYS = ("Enter", "Escape", "Tab", "Space", "Backspace", "Delete", "Insert", "Home", "End", "PageUp", "PageDown", "Left", "Right", "Up", "Down")
HELD = ("Control", "Shift", "Alt", "Meta")
KEY = re.compile(rf"(?:(?:{'|'.join(HELD)})\+)*(?:{'|'.join(KEYS)}|F[1-9]|F1[0-2]|{'|'.join(HELD)}|\S)")


def facts(event: str) -> set[str]:
    """The facts a surface says an event gives."""
    said = [surface.events[event] for surface in words.Surface.ALL.values() if event in surface.events]
    return {
        fact
        for text in said
        for part in re.findall(r"[Gg]ives ([^.]+)", text)
        for fact in re.findall(r"\b[a-z_]+\b", part)
    }


def names(f: Any) -> tuple[str, ...]:
    return f.__code__.co_varnames[: f.__code__.co_argcount]


def rules_given(effect: Any) -> list[Any]:
    """The values an effect computes from the event."""
    if isinstance(effect, words.Sets):
        return [effect.k.get("to")]
    if isinstance(effect, words.Runs):
        return list(effect.k.get("with_", {}).values())
    return []


def events(ns: dict[str, Any], entry: Any) -> Iterator[str]:
    """The facts a rule asks for that its event does not give."""
    done = (
        (act, effect)
        for act in getattr(entry, "acts", ())
        for effect in words.many(act.k.get("does", ()))
    )
    for act, effect in done:
        for given in rules_given(effect):
            if type(given).__name__ == "function":
                yield from unknown_facts(entry, act, effect, given)


def unknown_facts(entry: Any, act: Any, effect: Any, given: Any) -> Iterator[str]:
    known = (
        facts(act.of[1])
        | set(names(effect.of[0].run) if isinstance(effect, words.Runs) else ())
        | {attribute for attribute in vars(entry) if attribute[0] != "_"}
    )
    for asked in names(given):
        if asked not in known and asked not in given.__annotations__:
            offered = ", ".join(sorted(facts(act.of[1]))) or "nothing"
            yield (
                f"{entry.__name__}: {given.__name__} asks for {asked}, which the event {act.of[1]!r} does not give. "
                f"It gives {offered}"
            )


def misnamed_keys(entry: Any) -> Iterator[str]:
    """The keys of an entry's acts that the format does not name."""
    for act in many(getattr(entry, "acts", None)):
        key = act.k.get("key") if act.of[1] in ("key", "let go") else None
        if isinstance(key, str) and not KEY.fullmatch(key):
            yield (
                f"{entry.__name__}: {key!r} is no key. Write one character as it is typed, or {', '.join(KEYS)} or F1 to F12, "
                f"after {', '.join(HELD)} and a + when they are held"
            )


def shown(screen: Any, r: Any) -> bool:
    """Whether a screen lets the person know that a core ended in this result."""
    return (
        any(r in (act.k.get("on") or {}) for act in screen.acts)
        or r in many(getattr(screen, "says_nothing_on", ()))
        or r.__name__ in repr([vars(y) for y in walking.walk(screen.layout) if isinstance(y, words.Reading)])
        or any(
            type(w).__name__ == "ByKind" and len(w.of) > 1 and isinstance(w.of[1], dict) and r in w.of[1]
            for w in walking.walk(screen.layout)
        )
    )


def many(x: Any) -> Any:
    return x if isinstance(x, (tuple, list)) else () if x is None else (x,)


def runs_of(screen: Any) -> list[Any]:
    """Each run of a screen, held in an attribute or started by an act."""
    held = [v for v in vars(screen).values() if isinstance(v, words.Runs)]
    acted = [x for x in walking.walk(list(screen.acts)) if isinstance(x, words.Runs)]
    return list({id(run): run for run in held + acted}.values())


def bounded(f: Any) -> Any:
    return isinstance(f, words.Field) and {"least", "most", "longest", "shape"} & set(f.k)


def refused_by_person(value: Any) -> Any:
    """Whether a run input is what the person gave, and may be wrong."""
    if isinstance(value, words.Held):
        return value.of and bounded(value.of[0])
    return (
        isinstance(value, words.From)
        and value.of[0] == "held"
        and "wrong" not in value.k
        and bounded(value.k.get("of"))
    )


def inputs(ns: dict[str, Any], screen: Any) -> Iterator[str]:
    """The second starts and the wrong inputs that a screen's runs leave unsaid."""
    for run in runs_of(screen):
        run_name = next((attribute for attribute, v in vars(screen).items() if v is run), getattr(run.of[0], "__name__", "a core"))
        if "overlap" not in run.k:
            yield f"{screen.__name__}.{run_name} does not say what a second start does. Add overlap"
        given = run.k.get("with_", {}) if isinstance(run.k.get("with_", {}), dict) else {}
        for input_name, value in given.items():
            if refused_by_person(value):
                yield (
                    f"{screen.__name__}.{run_name} takes {input_name} from what the person gave, and nobody says what a wrong one does. "
                    "Write From('held', of=, wrong=)"
                )
            wrong = value.k.get("wrong") if isinstance(value, words.From) else None
            if wrong and getattr(screen, "layout", None) and not shown(screen, wrong):
                yield f"{screen.__name__}: nothing shows when {run_name} is refused with {wrong.__name__}"


def brought_records(result: Any, in_list: bool) -> Iterator[Any]:
    """The records that a result brings, as a list or one alone."""
    for value in vars(result).values():
        if isinstance(value, words.Field) and value.of:
            value = value.of[0]
        if in_list and isinstance(value, list) and value and isinstance(value[0], type):
            yield value[0]
        if not in_list and isinstance(value, type) and issubclass(value, words.Record):
            yield value


def is_record_list(part: Any) -> bool:
    return type(part) is words.Listed and isinstance(part.of[0], type) and issubclass(part.of[0], words.Record)


def doubly_loaded(screen: Any) -> Iterator[str]:
    loads = [v for v in vars(screen).values() if isinstance(v, words.Loads)]
    for part in walking.walk(screen.layout):
        if not is_record_list(part):
            continue
        record = part.of[0]
        sources = [
            load
            for load in loads
            if any(record in brought_records(result, True) for result in getattr(load.of[0], "results", ()))
        ]
        if len(sources) > 1:
            yield (
                f"{screen.__name__} lists {record.__name__}, and {len(sources)} loads bring a list of it. "
                "Name the one, as in Listed(load.result.name)"
            )


def has_unique_field(record: Any) -> bool:
    return any(isinstance(f, words.Field) and f.k.get("unique") for f in vars(record).values())


def unnamed_rows(screen: Any) -> Iterator[str]:
    """A listed record that a run brings one of, with no unique field to find its row."""
    listed = {w.of[0] for w in walking.walk(screen.layout) if type(w) is words.Listed and isinstance(w.of[0], type)}
    brought = (
        (result, record)
        for run in runs_of(screen)
        for result in getattr(run.of[0], "results", ())
        for record in brought_records(result, False)
    )
    for result, record in brought:
        if record in listed and not has_unique_field(record):
            yield (
                f"{screen.__name__} lists {record.__name__}, and {result.__name__} brings one. Nobody says which row that is. "
                f"Give the field that names a {record.__name__} unique=True"
            )


def lists(ns: dict[str, Any], screen: Any) -> Iterator[str]:
    """The lists of a screen whose source or rows are ambiguous."""
    yield from doubly_loaded(screen)
    yield from unnamed_rows(screen)


def check(path: str | Path, ns: dict[str, Any]) -> list[str]:
    out = [
        finding
        for file in folder.files(path)
        for finding in unrepeatable_moves(folder.tree(file.read_text()), ns)
    ]
    for entry in ns.values():
        if isinstance(entry, type) and issubclass(entry, words.Entry):
            out += events(ns, entry)
            out += inputs(ns, entry)
            out += misnamed_keys(entry)
            out += lists(ns, entry) if getattr(entry, "layout", None) else ()
    out += unfillable_places(ns)
    out += unopenable_app(ns)
    out += unexplained_free(ns)
    out += unplayed.unexplained(ns)
    out += shared_part.unsaid(ns)
    out += half_said_cookies(ns)
    out += unheard_addresses(ns)
    return out
