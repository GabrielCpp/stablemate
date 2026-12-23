"""What the app does against a step of its manual, told as a bug of the app."""

from __future__ import annotations

import ast
import linecache
import traceback
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from ostler.book.errors import BookError
from ostler.servicebook import asking, proving, words
from ostler.servicebook.judging import Account, Failed, NeverShown
from ostler.servicebook.report import BUG, Finding
from ostler.servicebook.seen import Sight
from ostler.servicebook.values import View, fill, short
from ostler.servicebook.wire import Said, arguments

PAGE_LETTERS = 3000


def found(name: str, manual: str, quoted: Sequence[proving.Step], error: Exception, differed: Sequence[Failed]) -> Finding | None:
    """The finding for the step of the manual the app does not keep, or nothing when the book is at fault. A step that reads
    what an answer lacks is the app's fault when the app gave that answer where the book says another."""
    if not quoted:
        return None
    where, step = f"{manual}, step {len(quoted)}", quoted[-1]
    if isinstance(error, proving.NotInApp):
        return Finding(BUG, name, where, step.text, str(error))
    if isinstance(error, NeverShown):
        return Finding(BUG, name, where, step.text, f"{error.mismatch.book}: {error.mismatch.service}", error.source)
    if isinstance(error, AssertionError) and (told := broken_claim(error)):
        claim, gave, at = told
        return Finding(BUG, name, where, step.text, "; ".join([f"`{claim}` did not hold", *gave]), at)
    if isinstance(error, AttributeError) and (isinstance(error.obj, AsGiven) or any(error.obj is each.view for each in differed)):
        frame = next((each for each in reversed(traceback.extract_tb(error.__traceback__)) if "/services/" in each.filename), None)
        if frame is not None:
            return Finding(BUG, name, where, step.text, str(error), f"{frame.filename.split('/services/')[-1]}:{frame.lineno}")
    return None


def failure(where: str, error: BaseException) -> Finding:
    """One finding for whatever stopped a journey, a promise or a box."""
    if isinstance(error, Failed):
        return Finding(error.mismatch.kind, error.element, f"{where}, {error.request}" if where else error.request,
                       error.mismatch.book, error.mismatch.service, error.source)
    last = traceback.extract_tb(error.__traceback__)
    book = next((frame for frame in reversed(last) if "/services/" in frame.filename), None)
    if book is None:
        if isinstance(error, (NameError, TypeError, AttributeError, LookupError)):
            raise error
        if isinstance(error, BookError):
            return Finding("Wrong", where, "", "the app lets this step be done", str(error))
        book = last[-1]
    at = f"{book.filename.split('/services/')[-1]}:{book.lineno}"
    if not isinstance(error, AssertionError):
        return Finding("Wrong", where, "", f"{book.line}", str(error) or type(error).__name__, at)
    told = broken_claim(error)
    return Finding("Wrong", where, "", f"{book.line}", "; ".join(["did not hold", *(told[1] if told else ())]), at)


def request_line(of: Any, sent: Mapping[str, Any], account: Account | None) -> str:
    who = f" as {account.actor.role}" if account else " with no account"
    if issubclass(of, words.Endpoint):
        return f"{fill(of.route, sent)}{who}"
    if issubclass(of, words.Rpc):
        return f"{of.method} {short(dict(sent))}{who}"
    if issubclass(of, words.Command):
        left = [name for name in asking.settings(of) if sent.get(name) is None]
        typed = " ".join(arguments(asking.typed(of), sent))
        return f"`{typed}`{who}{f', without {", ".join(left)}' if left else ''}"
    return f"message {short(dict(sent))}{who}"


def refuses(of: Any, said: Said) -> bool:
    """Whether the app turned the request down, whatever reason it gave."""
    if isinstance(said.code, int):
        return said.code >= (400 if issubclass(of, words.Endpoint) else 1)
    return said.code not in (None, "OK")


def as_answered(said: Said, sent: Mapping[str, Any]) -> View | None:
    """What the app answered, read without the book. Nothing when no answer came."""
    if said.code is None:
        return None
    body = _named(said.body)
    return View(said.code, said.text, {**sent, **(body if isinstance(body, AsGiven) else {})})


class AsGiven(dict[str, Any]):
    """An object the app gave where the book says another, read by name as a record is or by key as a mapping is."""

    def __getattr__(self, name: str) -> Any:
        if name in self:
            return self[name]
        raise AttributeError(f"the answer holds no {name}: {short(self)}", name=name, obj=self)

    def __missing__(self, name: str) -> Any:
        return getattr(self, name)


def _named(value: Any) -> Any:
    if isinstance(value, dict):
        return AsGiven({str(name): _named(each) for name, each in value.items()})
    return [_named(each) for each in value] if isinstance(value, list) else value


def broken_claim(error: AssertionError) -> tuple[str, list[str], str] | None:
    """The assertion of a book file that did not hold, what the app gave for each name in it, and where it stands."""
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
    return ast.unparse(held.test), gave, f"{file.split('/services/')[-1]}:{held.lineno}"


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
        yield name, _told(value)


def _told(value: Any) -> str:
    if isinstance(value, View):
        return _told(value.seen) if value.seen is not None else short(value.text)
    return short(" | ".join(value.text.splitlines()), PAGE_LETTERS) if isinstance(value, Sight) else short(value)
