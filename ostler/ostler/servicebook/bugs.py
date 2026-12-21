"""What the app does against a step of its manual, told as a bug of the app."""

from __future__ import annotations

import ast
import linecache
import traceback
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from ostler.servicebook import proving
from ostler.servicebook.judging import NeverShown
from ostler.servicebook.report import BUG, Finding
from ostler.servicebook.values import View, short


def found(name: str, manual: str, quoted: Sequence[proving.Step], error: Exception) -> Finding | None:
    """The finding for the step of the manual the app does not keep, or nothing when the book is at fault."""
    if not quoted:
        return None
    where, step = f"{manual}, step {len(quoted)}", quoted[-1]
    if isinstance(error, proving.NotInApp):
        return Finding(BUG, name, where, step.text, str(error))
    if isinstance(error, NeverShown):
        return Finding(BUG, name, where, step.text, f"{error.mismatch.book}: {error.mismatch.service}", error.source)
    if isinstance(error, AssertionError) and (told := broken_claim(error)):
        return Finding(BUG, name, where, step.text, *told)
    return None


def broken_claim(error: AssertionError) -> tuple[str, str] | None:
    """The assertion of a book file that did not hold, with what the app gave, and where it stands."""
    frames = [(frame, line) for frame, line in traceback.walk_tb(error.__traceback__) if "/services/" in frame.f_code.co_filename]
    if not frames:
        return None
    frame, line = frames[-1]
    file = frame.f_code.co_filename
    held = next((each for each in ast.walk(ast.parse("".join(linecache.getlines(file))))
                 if isinstance(each, ast.Assert) and each.lineno <= line <= (each.end_lineno or each.lineno)), None)
    if held is None:
        return None
    gave = [f"{name} = {value}" for name, value in _values(held.test, frame.f_locals)]
    return "; ".join([f"`{ast.unparse(held.test)}` did not hold", *gave]), f"{file.split('/services/')[-1]}:{held.lineno}"


def _values(test: ast.expr, names: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
    """What each name of the assertion held. A method that was called gives the value it was called on."""
    called = {id(each.func) for each in ast.walk(test) if isinstance(each, ast.Call)}
    whole = {id(each.value) for each in ast.walk(test) if isinstance(each, ast.Attribute) and id(each) not in called}
    told = set[str]()
    for each in ast.walk(test):
        if id(each) in whole or id(each) in called or not isinstance(each, (ast.Name, ast.Attribute)):
            continue
        path, node = [], each
        while isinstance(node, ast.Attribute):
            path.append(node.attr)
            node = node.value
        name = ast.unparse(each)
        if not isinstance(node, ast.Name) or node.id not in names or name in told:
            continue
        told.add(name)
        value = names[node.id]
        for part in reversed(path):
            value = getattr(value, part, None)
        yield name, short(value.text if isinstance(value, View) else value)
