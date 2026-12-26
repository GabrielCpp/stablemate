"""Runs each rule of a book beside the app's own code, on thousands of inputs made from its examples."""
from __future__ import annotations

import json
import math
import random
from collections.abc import Callable, Iterator
from typing import Any

from ostler import words
from ostler.layered.play.asking import fits
from ostler.layered.play.matching import Difference, brief
from ostler.layered.play.showing import as_json
from ostler.layered.rule import declared_raises, handed

EACH = 2000
ODD = " \t\n\"'\\/<&%.,;:-+0159aZé\u00a0"
_FAILS = object()


class Silent(Exception):
    """The program of the app gave no answer that can be read."""


def rules(ns: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in ns.items() if callable(value) and getattr(value, "examples", None)}


def made(rule: Any, count: int = EACH) -> list[tuple[Any, ...]]:
    """The inputs of the examples, then others made from them, each one its fields can hold."""
    drawn = random.Random(rule.__name__)
    known = [given for given, _ in rule.examples]
    kinds = [rule.__annotations__.get(name) for name in rule.__code__.co_varnames[: rule.__code__.co_argcount]]
    out = {repr(given): given for given in known}
    for _ in range(count * 3):
        if len(out) >= count:
            break
        given = tuple(varied(drawn, at, [each[number] for each in known]) for number, at in enumerate(drawn.choice(known)))
        if all(fits(kind, value) for kind, value in zip(kinds, given, strict=True) if isinstance(kind, words.Field)):
            out.setdefault(repr(given), given)
    return list(out.values())


def varied(drawn: random.Random, value: Any, others: list[Any]) -> Any:
    """A value near the one given, or the one another example has in its place."""
    if drawn.random() < 0.2:
        return drawn.choice(others)
    if isinstance(value, bool):
        return drawn.random() < 0.5
    if isinstance(value, int):
        return drawn.choice((0, 1, -1, value + 1, value - 1, -value, value * 10, drawn.randint(-1000, 1000), drawn.randint(0, 10**9)))
    if isinstance(value, float):
        return drawn.choice((0.0, -value, value * drawn.random(), value + drawn.random(), value * 1000, round(value, 2)))
    if isinstance(value, str):
        for _ in range(drawn.randint(1, 3)):
            value = edited(drawn, value, "".join(each for each in others if isinstance(each, str)) + ODD)
        return value
    if type(value) in (list, tuple) and value:
        items = list(value)
        at = drawn.randrange(len(items))
        items[at : at + 1] = drawn.choice(([], [items[at]] * 2, [varied(drawn, items[at], items)], [varied(drawn, items[at], items)]))
        return type(value)(items)
    return value


def edited(drawn: random.Random, text: str, letters: str) -> str:
    start = drawn.randint(0, len(text))
    end = min(len(text), start + drawn.randint(0, 3))
    return text[:start] + drawn.choice(("", drawn.choice(letters), text[start:end] * 2, text[start:end].swapcase())) + text[end:]


def beside(ns: dict[str, Any], ask: Callable[[str], str], left: dict[str, str]) -> Iterator[tuple[str, Difference, int]]:
    """Each rule that gives something else than the code of the app, with the shortest input that shows it."""
    asked: list[tuple[str, tuple[Any, ...], Any]] = []
    for name, rule in rules(ns).items():
        raises = declared_raises(rule)
        for given in made(rule):
            try:
                gives = as_json(rule(*handed(rule, given)))
                line = json.dumps({"rule": name, "inputs": as_json(given), "gives": gives})
            except BaseException as bad:  # noqa: BLE001, S112
                if isinstance(bad, KeyboardInterrupt):
                    raise
                if raises and isinstance(bad, raises):
                    try:
                        line = json.dumps({"rule": name, "inputs": as_json(given)})
                    except Exception:  # noqa: BLE001, S112
                        continue
                    if not endless(json.loads(line)):
                        asked.append((name, given, _FAILS))
                continue
            if not endless(json.loads(line)):
                asked.append((name, given, json.loads(line)["gives"]))
    told = ask("".join(json.dumps({"rule": name, "inputs": as_json(given)}) + "\n" for name, given, _ in asked)).splitlines()
    if len(told) != len(asked):
        raise Silent(f"it was asked {len(asked)} inputs and gave {len(told)} lines")
    wrong: dict[str, list[tuple[str, Difference]]] = {}
    for (name, given, gives), line in zip(asked, told, strict=True):
        try:
            came = json.loads(line)
        except ValueError as bad:
            raise Silent(f"it gave {brief(line)}, which is no JSON") from bad
        if came.get("unknown"):
            left[f"{name}, beside the app's code"] = "the program of the stack knows no such rule"
        elif gives is _FAILS:
            if not came.get("fails"):
                text = f"{name}{as_text(given)}: the book fails, the app's code gives {brief(came.get('gives'))}"
                wrong.setdefault(name, []).append((line_of(given), Difference(text)))
        elif came.get("fails") or not alike(gives, came.get("gives")):
            shown = "fails" if came.get("fails") else f"gives {brief(came.get('gives'))}"
            text = f"{name}{as_text(given)}: the book gives {brief(gives)}, the app's code {shown}"
            wrong.setdefault(name, []).append((line_of(given), Difference(text)))
    for name, found in wrong.items():
        yield name, min(found, key=lambda one: (len(one[0]), one[0]))[1], len(found)


def as_text(given: tuple[Any, ...]) -> str:
    return f"({', '.join(map(brief, given))})"


def line_of(given: tuple[Any, ...]) -> str:
    return json.dumps(as_json(given))


def endless(value: Any) -> bool:
    if isinstance(value, dict):
        return any(map(endless, value.values()))
    return any(map(endless, value)) if isinstance(value, list) else isinstance(value, float) and not math.isfinite(value)


def alike(one: Any, other: Any) -> bool:
    """Equal to the last digit, with true and 1 apart."""
    if isinstance(one, dict) and isinstance(other, dict):
        return one.keys() == other.keys() and all(alike(one[name], other[name]) for name in one)
    if isinstance(one, list) and isinstance(other, list):
        return len(one) == len(other) and all(map(alike, one, other))
    return one == other and isinstance(one, bool) == isinstance(other, bool)
