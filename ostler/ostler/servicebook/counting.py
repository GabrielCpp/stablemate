"""The count of the calls the stack's gate saw, for a journey that says how often an endpoint is called."""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

from ostler.servicebook import proving, words
from ostler.servicebook.forwarding import own_paths
from ostler.servicebook.invariants import page_files
from ostler.servicebook.judging import Failed, Mismatch
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.values import PLACE, View, short
from ostler.servicebook.waiting import SHOWS_SECONDS, patiently
from ostler.servicebook.wire import route_places

if TYPE_CHECKING:
    from ostler.servicebook.play import Player


def _times(count: int) -> str:
    return "once" if count == 1 else f"{count} times"


def _body(call: Mapping[str, Any]) -> Any:
    try:
        return json.loads(call.get("body", ""))
    except ValueError:
        return None


class Counting:
    def __init__(self, player: Player) -> None:
        self.player = player
        self.began = 0
        self.marks: dict[Any, int] = {}

    def begin(self) -> None:
        self.began, self.marks = len(self.player.stack.calls()), {}

    def count(self, step: proving.Counted) -> None:
        of = self.player.library.find(step.operation)
        if not (isinstance(of, type) and issubclass(of, words.Endpoint)):
            raise BookError(f"asked counts the calls to an HTTP endpoint, and {getattr(of, '__name__', of)} is none")
        wanted = self._narrowed(of, step.path)
        services = {self.player.stack.behind(entry.address).name for entry in self.player.library.home(of).service.entries if entry.address}
        since = self.marks.get(of, self.began)
        heard: list[dict[str, Any]] = []
        made: list[dict[str, Any]] = []
        for _ in patiently(SHOWS_SECONDS if step.times else 0, 0.2):
            heard = self.player.stack.calls(since)
            made = [call for call in heard if call["service"] in services and self._meets(of, call, wanted)]
            if len(made) >= step.times:
                break
        self.marks[of] = since + len(heard)
        if len(made) != step.times:
            listed = ", ".join(f"{call['method']} {call['path']}" for call in made)
            self._missed(of, f"is asked {_times(step.times)}", f"was asked {_times(len(made))}" + (f": {listed}" if listed else ""))
        else:
            for call in made:
                self._holds(of, step, call)

    def _holds(self, of: Any, step: proving.Counted, call: Mapping[str, Any]) -> None:
        sent = parse_qs(urlsplit(call["path"]).query, keep_blank_values=True)
        for name, value in step.query.items():
            if sent.get(name) != [value]:
                got = f"{name}={' and '.join(sent[name])}" if name in sent else f"no {name}"
                self._missed(of, f"is asked with {name}={value}", f"{call['method']} {call['path'].split('?')[0]} carried {got}")
        if step.carried is not None and (body := _body(call)) != step.carried:
            got = "no JSON that the gate kept" if body is None else short(json.dumps(body))
            self._missed(of, f"is asked with {short(json.dumps(step.carried))}", f"{call['method']} {call['path']} carried {got}")

    def _narrowed(self, of: Any, path: Mapping[str, Any]) -> dict[str, str]:
        places = PLACE.findall(of.route.split(" ", 1)[1].split("?")[0])
        for name in path:
            if name not in places:
                raise BookError(f"{of.__name__} has no path parameter {name}: its route is {of.route}")
        return {name: str(self.player.value(given, of.__module__)) for name, given in path.items()}

    def _meets(self, of: Any, call: Mapping[str, Any], wanted: Mapping[str, str]) -> bool:
        found = (route_places(of.route, call["method"], path) for path in own_paths(self.player.stack, call["service"], call["path"]))
        return any(places is not None and all(places[name] == value for name, value in wanted.items()) for places in found)

    def _missed(self, of: Any, wanted: str, got: str) -> None:
        failed = Failed(of.__name__, "asked", Mismatch(wanted, got), str(of.source))
        failed.view = View(None, "")
        self.player.past(failed)


def bad_counts(book: Book) -> Iterator[str]:
    """A count no play could hold, named before any play."""
    for path in page_files(book):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "asked"):
                continue
            for given in (each.value for each in node.keywords if each.arg == "times"):
                try:
                    times = ast.literal_eval(given)
                except ValueError:
                    continue
                if not isinstance(times, int) or isinstance(times, bool) or times < 0:
                    yield f"{path.relative_to(book.folder.parent).as_posix()}:{node.lineno} asks for {times} calls: times is a whole number, 0 or more"
