from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered import folder
from ostler.layered.rule import is_error_type
from ostler.layered.walking import looks, moves, sub, walk


def declared(entry: Any) -> list[Any]:
    """Every word an entry holds, in its attributes and its acts."""
    return list(walk([list(vars(entry).values()), list(entry.acts)]))


def wired_runs(ns: dict[str, Any]) -> list[Any]:
    held = [x for entry in sub(ns, words.Entry) for x in declared(entry)]
    return held + [value for value in ns.values() if isinstance(value, words.Runs)]


def act_effects(ns: dict[str, Any]) -> list[Any]:
    return [
        effect
        for entry in sub(ns, words.Entry)
        for act in entry.acts
        for does in (act.k.get("does"), *(act.k.get("on") or {}).values())
        for effect in (does if isinstance(does, tuple) else (does,))
    ]


def started_cores(core: Any, ns: dict[str, Any]) -> set[Any]:
    """A core and every core its run starts."""
    names = core.run.__code__.co_names if hasattr(core, "run") else ()
    inner = {
        found
        for called in names
        if isinstance(ns.get(called), type) and issubclass(ns[called], words.Core)
        for found in started_cores(ns[called], ns)
    }
    return {core} | inner


def unstarted_cores(ns: dict[str, Any], screens: list[Any]) -> Iterator[str]:
    """In a book of screens alone, the cores that no screen starts."""
    if not screens or [e for e in sub(ns, words.Entry) if not issubclass(e, words.Screen)]:
        return
    ran = [x.of[0] for x in wired_runs(ns) if isinstance(x, words.Runs)] + [
        x for x in act_effects(ns) if isinstance(x, type)
    ]
    for core in sub(ns, words.Core):
        if not any(core in started_cores(start, ns) for start in ran):
            yield f"no screen ever starts {core.__name__}"


def is_move(effect: Any) -> bool:
    return isinstance(effect, words.Move) or (isinstance(effect, type) and issubclass(effect, words.Move))


def reached_by_moves(ns: dict[str, Any]) -> set[Any]:
    """The places that a move of a core, an act or a run goes to."""
    entries = sub(ns, words.Entry)
    sources = {act.of[0] for entry in entries for act in entry.acts if isinstance(act.of[0], type)}
    return (
        {move.to for core in sub(ns, words.Core) for move in moves(core, ns)}
        | sources
        | {effect.to for effect in act_effects(ns) if is_move(effect)}
        | {move.to for x in wired_runs(ns) if isinstance(x, words.Runs) for move in moves(x.of[0], ns)}
    )


def linked_places(ns: dict[str, Any]) -> set[Any]:
    """The places that an entry hears, goes to or leads to."""
    entries = sub(ns, words.Entry)
    heard = {entry.hears for entry in entries if entry.hears}
    linked = {
        x.of[0]
        for entry in entries
        for x in declared(entry)
        if isinstance(x, (words.Goes, words.Leads))
        and x.of
        and isinstance(x.of[0], type)
        and issubclass(x.of[0], words.Place)
    }
    return heard | linked


def unreached_places(ns: dict[str, Any]) -> Iterator[str]:
    """The places no core reaches, and those written that nothing reads."""
    reached = reached_by_moves(ns) | linked_places(ns)
    for place in list(reached):
        reached |= {value for value in place.at.k.values() if isinstance(value, type)}
    read = {move.to for core in sub(ns, words.Core) for move in moves(core, ns) if looks(move)}
    for place in sub(ns, words.Place):
        if place not in reached:
            yield f"no core ever reaches {place.__name__}"
        elif (
            any(isinstance(v, words.Keeps) for v in vars(place).values())
            and place not in read
            and not place.read_by
        ):
            yield f"{place.__name__} is written and nothing reads it back"


def named_in(tree: ast.AST) -> Counter[str]:
    """How often each name is read or bound under a node."""
    return Counter(node.id for node in ast.walk(tree) if isinstance(node, ast.Name))


def unused_rules(path: str | Path, ns: dict[str, Any]) -> Iterator[str]:
    body = [node for file in folder.files(path) for node in folder.tree(file.read_text()).body]
    tree = ast.Module(body, [])
    rules = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and hasattr(ns.get(node.name), "examples")
    }
    named = named_in(tree)
    texts = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    for rule, definition in rules.items():
        if rule not in texts and named[rule] == named_in(definition)[rule]:
            yield f"{rule} is a rule nothing uses"


def unbroken_round_trips(ns: dict[str, Any]) -> Iterator[str]:
    """The stored forms whose way back does not return what was written."""
    for place in sub(ns, words.Place):
        for value in vars(place).values():
            written = value.k.get("written") if isinstance(value, words.Keeps) else None
            if isinstance(written, tuple):
                yield from lost_examples(place, written[0], written[1])


def lost_examples(place: Any, there: Any, back: Any) -> Iterator[str]:
    for inputs, stored in there.examples:
        if is_error_type(stored):
            continue
        if back(stored) != (inputs[0] if len(inputs) == 1 else inputs):
            yield f"{place.__name__}: {back.__name__} does not bring back what {there.__name__} wrote for {inputs!r}"
