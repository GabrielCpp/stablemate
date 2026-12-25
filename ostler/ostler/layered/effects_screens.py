from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered.walking import CONTROLS, fields, name, shows, sub, walk


def silent_parts(ns: dict[str, Any], screen: Any) -> Iterator[str]:
    """The parts of a screen that have no place, no effect, no use or nothing to show."""
    placed = {id(x) for x in walk(screen.layout)}
    used = {id(x) for x in walk(screen.acts)}
    yield from unplaced_parts(screen, placed)
    yield from unheard_controls(ns, screen)
    yield from unused_held(screen, placed | used)
    yield from unshown_runs(ns, screen, used)


def unplaced_parts(screen: Any, placed: set[int]) -> Iterator[str]:
    for attr, value in vars(screen).items():
        if isinstance(value, words.Part) and id(value) not in placed:
            yield f"{screen.__name__}.{attr} has no place in the layout"


def heard_parts(screen: Any) -> set[int]:
    """The parts that an act or a run takes part in."""
    sources = {id(act.of[0]) for act in screen.acts}
    in_acts = {id(x) for x in walk([list(act.k.values()) for act in screen.acts])}
    in_runs = {
        id(x)
        for value in vars(screen).values()
        if isinstance(value, words.Runs)
        for x in walk([list(value.k.values())])
    }
    return sources | in_acts | in_runs


def unheard_controls(ns: dict[str, Any], screen: Any) -> Iterator[str]:
    heard = heard_parts(screen)
    for part in walk(screen.layout):
        if (
            type(part).__name__ in CONTROLS
            and id(part) not in heard
            and "goes" not in part.k
            and not any(isinstance(given, words.Held) for given in part.of)
        ):
            yield f"{screen.__name__}: nobody says what {name(ns, screen, part)} does"


def unused_held(screen: Any, placed_or_used: set[int]) -> Iterator[str]:
    for attr, value in vars(screen).items():
        if isinstance(value, words.Held) and id(value) not in placed_or_used:
            yield f"{screen.__name__}.{attr} is held and never used"


def unshown_runs(ns: dict[str, Any], screen: Any, used: set[int]) -> Iterator[str]:
    """The runs that no control starts, and the ends of a run that nothing shows."""
    for attr, run in vars(screen).items():
        if not isinstance(run, words.Runs):
            continue
        answered = {end for act in screen.acts for end in (act.k.get("on") or {})}
        conditions = repr([vars(y) for y in walk(screen.layout) if isinstance(y, words.Reading)])
        if type(run) is words.Runs and id(run) not in used:
            yield f"{screen.__name__}.{attr} is never started by any control"
        held = {
            id(x)
            for said in vars(screen).values()
            if isinstance(said, words.Said)
            for x in walk([said])
        }
        for end in getattr(run.of[0], "results", ()):
            if any(id(field) in held for field in vars(end).values()):
                continue
            if (
                end not in answered
                and end.__name__ not in conditions
                and not shows(ns, screen, end)
                and end not in getattr(screen, "says_nothing_on", ())
            ):
                yield f"{screen.__name__}: nothing shows when {run.of[0].__name__} ends in {end.__name__}"


def unfilled_screens(ns: dict[str, Any], screens: list[Any]) -> Iterator[str]:
    """The inputs of a run that nobody gives, and the fields on a screen that no result brings."""
    for screen in screens:
        brought: set[int] = set()
        for run in vars(screen).values():
            if not isinstance(run, words.Runs):
                continue
            brought |= brought_fields(run)
            yield from ungiven_inputs(screen, run)
        brought |= held_fields(ns, screen)
        yield from unbrought_fields(ns, screen, brought)


def brought_fields(run: Any) -> set[int]:
    """The fields that the ends of a run bring."""
    brought: set[int] = set()
    for end in getattr(run.of[0], "results", ()):
        for value in vars(end).values():
            item = value[0] if isinstance(value, list) and value else value
            if isinstance(item, type) and issubclass(item, words.Record):
                brought |= {id(x) for x in vars(item).values()}
            elif isinstance(item, words.Field):
                brought.add(id(item))
    return brought


def ungiven_inputs(screen: Any, run: Any) -> Iterator[str]:
    core = run.of[0]
    if not hasattr(core, "run"):
        return
    given = (
        set(re.findall(r"{(\w+)", screen.address or ""))
        | set(screen.takes)
        | set(run.k.get("with_", {}))
        | {attr for attr, value in vars(screen).items() if isinstance(value, words.Held)}
    )
    code = core.run.__code__
    required = code.co_varnames[1 : code.co_argcount - len(core.run.__defaults__ or ())]
    for input_name in required:
        if input_name not in given:
            yield f"{screen.__name__}: nobody says where {core.__name__} gets {input_name}"


def held_fields(ns: dict[str, Any], screen: Any) -> set[int]:
    """The fields a screen holds itself, which no place keeps."""
    stored = {
        id(value.of[0])
        for place in sub(ns, words.Place)
        for value in vars(place).values()
        if isinstance(value, words.Keeps)
    }
    return {
        id(value.of[0])
        for value in vars(screen).values()
        if isinstance(value, words.Held)
        and isinstance(value.of[0], words.Field)
        and id(value.of[0]) not in stored
    }


def is_nested_record(ns: dict[str, Any], record: Any) -> bool:
    """Whether a field of some record holds this record."""
    return any(
        record.__name__ in repr(field.of)
        for value in ns.values()
        if isinstance(value, type) and issubclass(value, words.Record)
        for field in vars(value).values()
        if isinstance(field, words.Field)
    )


def unbrought_fields(ns: dict[str, Any], screen: Any, brought: set[int]) -> Iterator[str]:
    for field in fields(screen.layout).values():
        owner = field.__dict__.get("owner")
        if (
            owner in list(ns.values())
            and issubclass(owner, words.Record)
            and not is_nested_record(ns, owner)
            and id(field) not in brought
        ):
            yield f"{screen.__name__} shows {owner.__name__}.{field.__dict__['name']} and no result brings it"


def unsaid_access(ns: dict[str, Any], screens: list[Any]) -> Iterator[str]:
    """A focus with no cursor position, and a screen that anyone or nobody may open."""
    for screen in screens:
        for effect in walk(screen.acts):
            if (
                isinstance(effect, words.Focus)
                and type(effect.of[0]).__name__ in ("TextBox", "TextArea")
                and "select" not in effect.k
            ):
                yield f"{screen.__name__}: Focus {name(ns, screen, effect.of[0])} does not say where the cursor lands"
        if not (getattr(screen, "open_to", None) or sub(ns, words.Around)):
            yield f"{screen.__name__} does not say who may open it"
