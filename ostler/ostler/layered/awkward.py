from __future__ import annotations

import ast
import re
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from ostler import words
from ostler.layered import folder
from ostler.layered.rule import declared_raises


def fits(f, v):
    """Whether a value is one the field allows."""
    if isinstance(f, type) and isinstance(v, (tuple, list)):
        return len(v) == len([x for x in vars(f).values() if isinstance(x, words.Field)])
    facts = getattr(f, "k", {})
    of: tuple[Any, ...] = getattr(f, "of", ())
    if of and isinstance(of[0], words.Field):
        return fits(of[0], v)
    if len(of) > 1 and isinstance(of[0], str):
        return v in of
    if facts.get("shape"):
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return facts.get("least", v) <= v <= facts.get("most", v)
    return not isinstance(v, (str, tuple, list)) or facts.get("least", 0) <= len(v) <= facts.get("longest", len(v))


STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d")


PATIENCE = 2


@contextmanager
def in_time() -> Iterator[None]:
    """Stops a rule that is still busy after the time a check waits for one value."""
    until = time.monotonic() + PATIENCE

    def watch(*_: Any) -> Any:
        if time.monotonic() > until:
            raise TimeoutError
        return watch

    before = sys.gettrace()
    sys.settrace(watch)
    try:
        yield
    finally:
        sys.settrace(before)


def awkward(v, same):
    if isinstance(v, bool):
        return [not v]
    if isinstance(v, str):
        return ["", " ", v + " ", v.upper(), v * 50, "é", "line\nline"]
    if isinstance(v, int):
        return [0, -1, v + 1, 100]
    if isinstance(v, float):
        return [0.0, -v, v / 3, 100.0]
    if isinstance(v, (list, tuple)):
        return [] if same else [type(v)()]
    return []


def met_outside(path) -> set[str]:
    """The names used outside the rules, where a value that a person or another program sent can come in."""
    return {
        node.id
        for file in folder.files(path)
        if file.relative_to(path).parts[0] != "rules"
        for node in ast.walk(folder.tree(file.read_text()))
        if isinstance(node, ast.Name)
    }


def check(path, ns):
    """Calls each rule that something outside the rules uses with awkward values, and says which one stops it."""
    out = []
    met = met_outside(path)
    for name, f in ns.items():
        if name in met and "examples" in getattr(f, "__dict__", {}):
            out += stopped_by(name, f)
    return out


def names_a_case(said: list[Any], i: int, value: Any) -> bool:
    """Whether an input is one of a few words that pick a case, so no other word fits."""
    return bool(
        isinstance(value, str)
        and all(isinstance(b[i], str) for b in said)
        and len({b[i] for b in said}) < len(said) / 2 + 1
        and len(said) > 2
        and value.isidentifier()
    )


def stopped_by(name: str, f: Any) -> Iterator[str]:
    """What stops a rule, with each input swapped in one example. Trying each example too multiplies the calls and finds the same."""
    said = [a for a, _ in f.examples]
    for i in range(min((len(a) for a in said), default=0)):
        field = f.__annotations__.get(f.__code__.co_varnames[i])
        lengths = {len(a[i]) if isinstance(a[i], (list, tuple)) else None for a in said}
        same = len(said) > 1 and len(lengths) == 1
        for example in said:
            value = example[i]
            stamp = field is None and isinstance(value, str) and STAMP.match(value)
            if stamp or names_a_case(said, i, value) or not awkward(value, same):
                continue
            failure = first_failure(name, f, field, example, i, same)
            if failure:
                yield failure
            break


def first_failure(
    name: str, f: Any, field: Any, example: tuple[Any, ...], i: int, same: bool
) -> str | None:
    """The first awkward value in one input that stops the rule."""
    value = example[i]
    raises = declared_raises(f)
    for other in awkward(value, same):
        if not fits(field, other):
            continue
        swapped = example[:i] + (other,) + example[i + 1 :]
        try:
            with in_time():
                f(*words.handed(f, swapped))
        except TimeoutError:
            return f"{name}: the example {example!r:.60} works, and {other!r:.40} in its place is not done after {PATIENCE} seconds. State the least and the most its input allows"
        except BaseException as e:
            if isinstance(e, KeyboardInterrupt):
                raise
            if raises and isinstance(e, raises):
                continue
            return f"{name}: the example {example!r:.60} works, and {other!r:.40} in its place stops with {type(e).__name__}. Give a result or None for each value its input allows"
    return None
