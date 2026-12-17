"""Which declarations of a repository's books a change touches."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from ostler.book.codereach import CodeReach, changed_symbols
from ostler.book.codeunits import language_of
from ostler.book.sources import git
from ostler.servicebook import words
from ostler.servicebook.cases import Key, Reader
from ostler.servicebook.states import From, declared

CARRIES = ("comes_from", "failed")


@dataclass(frozen=True)
class Place:
    """One pointer of a book: what it stands behind, and the one declaration it names, or None for the whole element."""

    element: Any
    name: str | None
    pointer: str


class Changes:
    """The places a change lands on, among everything the given elements reach."""

    def __init__(self, reader: Reader, interfaces: list[Any], code: CodeReach | None) -> None:
        self.reader, self.interfaces, self.code = reader, interfaces, code
        self.chains = {id(each): list(reader.chain(each)) for each in interfaces}
        self.places = [place for each in interfaces for of in self.chains[id(each)] for place in places_of(of)]
        self.reached: dict[str, set[str]] = {}

    def landing(self, changed: str) -> set[str]:
        """The pointers nearest to one changed symbol: itself, else each that reaches it through no other."""
        every = {place.pointer for place in self.places}
        exact = {pointer for pointer in every if same(pointer, changed)}
        if exact or self.code is None:
            return exact
        near = {pointer for pointer in every if self.reaches(self.code, pointer, changed)}
        return {one for one in near if not any(
            other != one and self.reaches(self.code, one, other) and not self.reaches(self.code, other, one) for other in near)}

    def reaches(self, code: CodeReach, pointer: str, symbol: str) -> bool:
        return any(same(one, symbol) for one in self.reach(code, pointer))

    def reach(self, code: CodeReach, pointer: str) -> set[str]:
        if pointer not in self.reached:
            path, _, name = pointer.partition("::")
            self.reached[pointer] = set(code.reach(path, name or None).symbols)
        return self.reached[pointer]

    def vary(self, interface: Any, pointers: set[str], things: set[int]) -> set[Key] | None:
        """What has to vary for one interface, or None when the change does not reach it."""
        groups = self.reader.groups(interface)
        chain = self.chains[id(interface)]
        hit = {key for key, group in groups.items() if pointers & set(group.code) or things & set(self.linked(group.of))}
        whole = [each for each in chain if any(id(each) in things or self.carried(each) & things or place.pointer in pointers
                                               for place in places_of(each) if place.name is None)]
        if not hit and not whole:
            return None
        hit |= {key for key in groups if key[0] in {each.__name__ for each in whole}}
        links = {id(self.reader.library.find(groups[key].of)) for key in hit if groups[key].of is not None}
        return hit | {key for key, group in groups.items() if group.of is not None and id(self.reader.library.find(group.of)) in links}

    def linked(self, of: Any) -> Iterator[int]:
        """What a declaration is linked to, and the place that thing is kept in."""
        while of is not None:
            found = self.reader.library.find(of)
            yield id(found)
            of = getattr(found, "kept_in", None) if isinstance(found, type) else None

    def carried(self, element: Any) -> set[int]:
        return {one for name in CARRIES for one in self.linked(getattr(element, name, None))}

    def things(self, name: str) -> set[int]:
        """Everything a book calls by this name: an element, or a flag by the name its service gives it."""
        return {id(each) for book in self.reader.library.books.values() for called, each in book.elements.items()
                if called.partition("@")[0] == name or (isinstance(each, words.Flag) and each.name == name)} | {
            id(of) for key in self.interfaces for group in self.reader.groups(key).values()
            if isinstance(of := group.of, words.Flag) and of.name == name}


def same(one: str, other: str) -> bool:
    """Whether two pointers name one symbol, when either may leave out the type a method belongs to."""
    (path, _, name), (there, _, called) = one.partition("::"), other.partition("::")
    return path == there and (name == called or name.endswith(f".{called}") or called.endswith(f".{name}"))


def places_of(element: Any) -> list[Place]:
    said = getattr(element, "source", ())
    whole = [Place(element, None, pointer) for pointer in ((said,) if isinstance(said, str) else said)]
    return whole + [Place(element, name, pointer) for name, each in declared(element).items()
                    if not isinstance(each, From) or each.code for pointer in each.code]


def changed_since(app: str, commit: str, under: Iterable[str]) -> list[str]:
    """Every symbol the code changed since a commit, as `path::name`, and each file no language reads as `path::`."""
    paths = git(app, "diff", "--name-only", "--relative", commit, "HEAD", "--", *under).splitlines()
    return [f"{path}::{name}" for path in paths
            for name in (changed_symbols(app, path, commit, "HEAD") if language_of(path) else [""])]
