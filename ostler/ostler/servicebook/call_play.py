"""Holds what each service of a book asked of the others against what the book says it asks."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler.servicebook import asking, words
from ostler.servicebook.forwarding import own_paths
from ostler.servicebook.loading import Book
from ostler.servicebook.report import Finding
from ostler.servicebook.states import From
from ostler.servicebook.wire import route_matches


def play_calls(probes: Any) -> None:
    stack, library, book = probes.player.stack, probes.library, probes.book
    own = {stack.behind(entry.address).name for entry in book.service.entries}
    near = [library.book(each) for each in library.siblings(book.repository)]
    beside = [each for each in near if any(stack.behind(entry.address).name in own for entry in each.service.entries)]
    stated: dict[str, dict[int, Any]] = {}
    for each in beside:
        for asked in _stated(probes, each):
            stated.setdefault(library.home(asked).module, {})[id(asked)] = asked
    wanted = {id(asked): asked for mine in book.of(words.Operation) for asked in map(library.asked, getattr(mine, "calls", ()))}
    parts = {each.book: probes.player.part(each) for each in library.dependencies(book.repository)
             if each.book in stated and library.book(each.book).service.entries}
    made = [each for each in stack.calls() if each["caller"] in own]
    for module, routes in stated.items():
        entries = library.book(module).service.entries
        if module == book.module or not entries:
            continue
        part = parts.get(module) or stack.behind(entries[0].address)
        seen = [each for each in made if each["service"] == part.name]
        endpoints = [of for of in routes.values() if issubclass(of, words.Endpoint)]
        for each in seen:
            if not any(_meets(stack, of, each) for of in endpoints):
                probes.report.found(Finding("Missing", book.service.name, "", f"names no call to {module}",
                                            f"asked it {each['method']} {each['path'].split('?')[0]}"))
        for of in endpoints:
            if id(of) in wanted and not any(_meets(stack, of, each) for each in seen):
                probes.unplayed(of, f"nothing made {book.service.name} call it")


def _meets(stack: Any, of: Any, call: dict[str, Any]) -> bool:
    """Whether a call is one of the endpoint, under its own path or the one a gateway passed on."""
    return any(route_matches(of.route, call["method"], path) for path in own_paths(stack, call["service"], call["path"]))


def _stated(probes: Any, book: Book) -> Iterator[Any]:
    """Every operation of another system that a surface of the book comes down to."""
    waiting = [*book.of(words.Operation), *book.of(words.Screen), *book.of(words.Interaction)]
    met = set[int]()
    while waiting:
        of = probes.library.find(waiting.pop())
        if id(of) in met:
            continue
        met.add(id(of))
        if issubclass(of, words.Operation) and probes.library.home(of) is not book:
            yield of
            continue
        calls = [*getattr(of, "calls", ()), *(each for each in getattr(of, "reads", ()) if isinstance(each, words.Call))]
        waiting += [probes.library.asked(each) for each in calls]
        waiting += [each.element for each in probes.player.judge.outcomes.reader.effective_declared(of).values() if isinstance(each, From)]
        waiting += [each.element for each in asking.unshown(of)]
