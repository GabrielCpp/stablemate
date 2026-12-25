from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler import words

CONTROLS = {"Button", "Link", "TextBox", "TextArea", "Check", "Pick", "Slider", "FileBox"}


def walk(x: Any, seen: set[int] | None = None) -> Iterator[Any]:
    """Every word and condition inside a value, each once."""
    seen = set() if seen is None else seen
    if isinstance(x, (list, tuple)):
        for item in x:
            yield from walk(item, seen)
    elif isinstance(x, dict):
        yield from walk(list(x.values()), seen)
    elif isinstance(x, (words.Said, words.Reading)) and id(x) not in seen:
        seen.add(id(x))
        yield x
        for value in vars(x).values():
            yield from walk(list(value.values()) if isinstance(value, dict) else value, seen)


def sub(ns: dict[str, Any], base: type) -> list[Any]:
    """The classes of the book that extend a word."""
    return [
        v
        for v in ns.values()
        if isinstance(v, type) and issubclass(v, base) and v is not base and not v.__module__.startswith("ostler.")
    ]


def moves(core: Any, ns: dict[str, Any]) -> list[Any]:
    """The moves a core makes, itself or through the cores it starts."""
    if isinstance(core, type) and issubclass(core, words.Move):
        return [core]
    if not hasattr(core, "run"):
        return []
    found: list[Any] = []
    for called_name in core.run.__code__.co_names:
        value = ns.get(called_name)
        if isinstance(value, type) and issubclass(value, words.Move):
            found.append(value)
        elif isinstance(value, type) and issubclass(value, words.Core) and value is not core:
            found += moves(value, ns)
    return found


LOOKS = ("read", "list", "see", "find", "get", "ask", "secret read")


def looks(move: Any) -> bool:
    return move.does in LOOKS or bool(move.gives)


def reads(core: Any, ns: dict[str, Any]) -> set[Any]:
    return {move.to for move in moves(core, ns) if looks(move)}


def shows(ns: dict[str, Any], screen: Any, result: Any) -> list[str]:
    """The names of the parts that stand on a screen for one end of a core."""
    found: list[str] = []
    for part in walk(screen.layout):
        kind = type(part).__name__
        if kind == "ByKind" and len(part.of) > 1 and isinstance(part.of[1], dict) and result in part.of[1]:
            found.append(name(ns, screen, part.of[1][result]))
        if kind == "When" and any(
            isinstance(y, words.Reading) and y.name == "gives" and result in y.a for y in walk([part.of[0]])
        ):
            found += [name(ns, screen, x) for x in part.of[1:]]
    return found


def name(ns: dict[str, Any], screen: Any, part: Any) -> str:
    """What the book calls a part: its attribute on the screen, its name in the book, or its word."""
    if isinstance(part, str):
        return part
    for attr, value in vars(screen).items():
        if value is part:
            return attr
    for attr, value in ns.items():
        if value is part:
            return attr
    inner = (
        f"({name(ns, screen, part.of[0])})"
        if isinstance(getattr(part, "of", None), tuple) and part.of and not isinstance(part.of[0], str)
        else ""
    )
    return type(part).__name__ + inner


def typed(x: Any) -> bool:
    """Whether this is a box that starts with a fixed value."""
    return isinstance(x, words.Held) and isinstance(x.k.get("starts"), (str, int, float, bool))


def fields(x: Any, seen: set[int] | None = None) -> dict[int, Any]:
    """The fields a page shows. What a run is handed, and a box that starts with a fixed value, show nothing that is stored."""
    seen = set() if seen is None else seen
    if isinstance(x, (list, tuple)):
        return {key: field for item in x for key, field in fields(item, seen).items()}
    if isinstance(x, dict):
        return fields(list(x.values()), seen)
    if not isinstance(x, (words.Said, words.Reading)) or id(x) in seen or typed(x):
        return {}
    seen.add(id(x))
    here = {id(x): x} if type(x) is words.Field else {}
    inside = dict(vars(x))
    if isinstance(x, words.Runs):
        inside["k"] = {arg: value for arg, value in x.k.items() if arg != "with_"}
    return here | fields(inside, seen)


def listed(act: Any) -> tuple[Any, ...]:
    """What an act does, always as a tuple."""
    does = act.k.get("does", ())
    return does if isinstance(does, tuple) else (does,)


def called(place: Any, keeps: Any) -> str:
    """The name of a kept field on its place."""
    if len(keeps.of) > 1:
        return keeps.of[1]
    return next((attr for attr, value in vars(place).items() if value is keeps), "?")


def opened(screen: Any) -> list[Any]:
    """The runs that start when the page opens."""
    return [
        effect
        for act in screen.acts
        if act.of[0] is words.page and act.of[1] == "opens"
        for effect in listed(act)
        if isinstance(effect, words.Runs)
    ]
