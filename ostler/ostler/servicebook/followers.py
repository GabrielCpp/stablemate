"""Who feels a change of a call: every surface that asks for it, through any number of calls between them."""

from __future__ import annotations

from collections.abc import Collection, Iterator
from types import CodeType, FunctionType
from typing import Any

from ostler.servicebook import asking, proving, words
from ostler.servicebook.cases import Reader
from ostler.servicebook.framing import frame_of
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.states import From, declared


def followers(reader: Reader, seeds: Collection[int], books: list[Book]) -> set[int]:
    """The seeds, and the surfaces of the books that ask for one of them or for one of their followers."""
    asked = {id(surface): set(_asked(reader, surface)) for book in books for surface in reader.interfaces(book)}
    found, fresh = set(seeds), set(seeds)
    while fresh:
        fresh = {surface for surface, calls in asked.items() if surface not in found and calls & fresh}
        found |= fresh
    return found


def elsewhere(library: Library, repository: str) -> tuple[list[Book], list[str]]:
    """The books of other repositories that name this one, or name one that does, and why one of them does not read."""
    left = {folder.name: folder for folder in library.root.joinpath("services").iterdir()
            if folder.is_dir() and folder.name not in (repository, "third_party")}
    named, reached = [repository], list[str]()
    for name in named:
        for each, folder in list(left.items()):
            if any(f"services.{name}." in file.read_text(encoding="utf-8") for file in folder.rglob("*.py")):
                del left[each]
                named.append(each)
                reached += library.siblings(each)
    books, unread = list[Book](), list[str]()
    for module in reached:
        try:
            books.append(library.book(module))
        except BookError as why:
            unread.append(f"not read: {module}: {why}")
    return books, unread


def journeys_over(book: Book, surfaces: Collection[int]) -> list[Any]:
    """The journeys and promises of a book whose steps name one of the surfaces."""
    return [each for each in (*book.of(words.Journey), *book.of(words.Promise)) if any(id(step) in surfaces for step in stepped(each))]


def plays_named(book: Book, only: Collection[str]) -> tuple[set[str], list[str]]:
    """The names to play, with the journeys that go through each named screen or act, and the named ones no journey goes through."""
    shown = [name for name in only if issubclass(book.elements[name], (words.Screen, words.Interaction))]
    acts = {id(act): {id(act), *_landed(act)} for act in book.of(words.Interaction)}
    over = {name: {each.__name__ for each in journeys_over(book, _ways_to(id(book.elements[name]), acts))} for name in shown}
    return set(only).union(*over.values()), sorted(name for name, journeys in over.items() if not journeys)


def stepped(journey: Any) -> Iterator[Any]:
    """Every element a journey's steps name, through the fixtures it calls."""
    yield from _elements(journey.steps, set[int]())


def _landed(act: Any) -> Iterator[int]:
    """The screens an interaction's result names."""
    yield from (id(each) for each in _elements(getattr(act, "result", None), set[int]()) if issubclass(each, words.Screen))


def _ways_to(surface: int, acts: dict[int, set[int]]) -> set[int]:
    """The surface, with every interaction that lands on it."""
    return {surface, *(act for act, reached in acts.items() if surface in reached)}


def _asked(reader: Reader, surface: Any) -> Iterator[int]:
    asks = [*getattr(surface, "calls", ()), *getattr(surface, "reads", ()), getattr(surface, "sends", None)]
    screen = surface.on if issubclass(surface, words.Interaction) else surface
    if isinstance(screen, type) and issubclass(screen, words.Screen) and (frame := frame_of(screen)) is not None:
        asks.append(frame)
    if issubclass(surface, words.Interaction):
        yield from _landed(surface)
    for each in (surface, *(_operation(reader.library, one) for one in asks if one is not None)):
        for below in reader.chain(each):
            if below is not surface:
                yield id(below)
            for decl in (*declared(below).values(), *asking.unshown(below)):
                if isinstance(decl, From):
                    yield id(reader.library.find(decl.element))


def _operation(library: Library, one: Any) -> Any:
    return library.asked(one) if isinstance(one, words.Call) else library.find(one.element if isinstance(one, From) else one)


def _elements(function: Any, seen: set[int]) -> Iterator[Any]:
    if not isinstance(function, FunctionType) or id(function) in seen:
        return
    seen.add(id(function))
    for name in _names(function.__code__):
        value = function.__globals__.get(name)
        if isinstance(value, proving.Fixture):
            yield from _elements(value.steps, seen)
        elif isinstance(value, type) and issubclass(value, words.Element):
            yield value


def _names(code: CodeType) -> Iterator[str]:
    yield from code.co_names
    for each in code.co_consts:
        if isinstance(each, CodeType):
            yield from _names(each)
