"""What a scene's state gives each input of a decision: the value of a flag, the answer a page's request was told to
give, a field of the record, and whether one input's value is among another's. An input the state does not hold has no
value, so no combination that fixes it is reached."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Iterator

from ostler.book.cast import SOLE
from ostler.book.decisioncover import PLAIN, normal

SKIPPED = frozenset({"told", "log", "view", "today"})
WIDTH = 20
DEPTH = 3

DIMENSIONS = {
    "flag": ("off", "on"),
    "answer": ("empty", "error", "ok"),
    "field": ("set", "unset"),
    "member": ("no", "yes"),
    "class": ("no", "yes"),
}


def scenes_of(service: Any) -> list[tuple[str, Any]]:
    """The model of each scene of each matrix, under the name `Record:scene`."""
    found: list[tuple[str, Any]] = []
    for axes in getattr(service, "matrices", ()):
        for scene in axes.scenes:
            try:
                found.append(
                    (
                        f"{axes.record}:{scene.name}",
                        scene.arrange(service.new_model(axes.today)),
                    )
                )
            except Exception:
                continue
    return found


def members(node: Any) -> Iterator[tuple[str, Any]]:
    if isinstance(node, dict):
        yield from (
            (key, item)
            for key, item in list(node.items())[:WIDTH]
            if isinstance(key, str)
        )
    elif isinstance(node, (list, tuple, set, frozenset)):
        yield from (("", item) for item in list(node)[:WIDTH])
    elif hasattr(node, "__dict__"):
        yield from (
            (key, item)
            for key, item in vars(node).items()
            if not key.startswith("_") and key not in SKIPPED
        )


def held(model: Any, name: str) -> list[Any]:
    """The values of every attribute of the record graph named `name`, whatever the case of its words."""
    found: list[Any] = []
    seen: set[int] = set()
    queue = [(model, 0)]
    while queue:
        node, depth = queue.pop(0)
        if id(node) in seen or depth > DEPTH:
            continue
        seen.add(id(node))
        for key, item in members(node):
            if normal(key) == name:
                found.append(item)
            if not isinstance(item, PLAIN) and not callable(item):
                queue.append((item, depth + 1))
    return found


def truthy(item: Any) -> bool:
    try:
        return bool(item)
    except Exception:
        return True


def plain_of(item: Any) -> set[Any]:
    if isinstance(item, PLAIN):
        return {item}
    return {inner for _, inner in members(item) if isinstance(inner, PLAIN)}


def raws(model: Any, side: str) -> set[Any] | None:
    out: set[Any] = set()
    for part in side.split("+"):
        kind, _, rest = part.partition(":")
        values = held(model, normal(rest.rsplit(".", 1)[-1])) if kind == "field" else []
        if not values:
            return None
        for item in values:
            out |= plain_of(item)
    return out


def answered(model: Any, rest: str) -> str | None:
    ask = getattr(model, "page_answer", None)
    if not callable(ask):
        return None
    method, _, path = rest.partition(" ")
    given = ask(SimpleNamespace(method=method, path=path))
    if given is None:
        return "ok"
    if getattr(given, "status", 200) >= 400:
        return "error"
    return "empty" if getattr(given, "body", None) in ("[]", "{}", "", [], {}) else "ok"


def value(model: Any, one: str) -> str | None:
    """The value the scene's state gives one input, or None where the state does not say."""
    kind, _, rest = one.partition(":")
    if kind == "flag":
        reads = getattr(model, "flag", None)
        return (
            None
            if not callable(reads)
            else "on"
            if reads(SimpleNamespace(key=rest, default="off"), SOLE) == "on"
            else "off"
        )
    if kind == "answer":
        return answered(model, rest)
    if kind == "field":
        found = held(model, normal(rest.rsplit(".", 1)[-1]))
        return (
            None
            if not found
            else "set"
            if any(truthy(item) for item in found)
            else "unset"
        )
    if kind == "member":
        wanted, _, holder = rest.partition(" in ")
        have, among = raws(model, wanted), raws(model, holder)
        return (
            None if have is None or among is None else "yes" if have <= among else "no"
        )
    return None
