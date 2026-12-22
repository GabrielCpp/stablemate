"""Which declarations of a repository's books a change touches."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from ostler.book.codereach import CodeReach, changed_symbols_batch
from ostler.book.codeunits import language_of
from ostler.book.sources import git, story_commits
from ostler.servicebook import words
from ostler.servicebook.cases import Key, Reader
from ostler.servicebook.states import From, Group, InBrowser, InMemory, declared, held_in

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
        self.chains = {id(each): list(reader.reaches(each)) for each in interfaces}
        self.places = [place for each in interfaces for of in self.chains[id(each)] for place in places_of(of)]
        self.every = {place.pointer for place in self.places}
        self.reached: dict[str, set[str]] = {}
        self.reached_by_path: dict[str, dict[str, set[str]]] = {}

    def landing(self, changed: str) -> set[str]:
        """The pointers nearest to one changed symbol: itself, else each that reaches it through no other."""
        exact = {pointer for pointer in self.every if same(pointer, changed)}
        if exact or self.code is None:
            return exact
        near = {pointer for pointer in self.every if self.reaches(self.code, pointer, changed)}
        return {one for one in near if not any(
            other != one and self.reaches(self.code, one, other) and not self.reaches(self.code, other, one) for other in near)}

    def reaches(self, code: CodeReach, pointer: str, symbol: str) -> bool:
        path, _, name = symbol.partition("::")
        names = self.reach_by_path(code, pointer).get(path)
        if not names:
            return False
        if name in names:
            return True
        return any(one.endswith(f".{name}") or name.endswith(f".{one}") for one in names)

    def reach(self, code: CodeReach, pointer: str) -> set[str]:
        if pointer not in self.reached:
            path, _, name = pointer.partition("::")
            self.reached[pointer] = set(code.reach(path, name or None).symbols)
        return self.reached[pointer]

    def reach_by_path(self, code: CodeReach, pointer: str) -> dict[str, set[str]]:
        if pointer not in self.reached_by_path:
            by_path: dict[str, set[str]] = {}
            for one in self.reach(code, pointer):
                path, _, name = one.partition("::")
                by_path.setdefault(path, set()).add(name)
            self.reached_by_path[pointer] = by_path
        return self.reached_by_path[pointer]

    def vary(self, interface: Any, pointers: set[str], things: set[int]) -> set[Key] | None:
        """What has to vary for one interface, or None when the change does not reach it."""
        groups = self.reader.groups(interface)
        chain = self.chains[id(interface)]
        hit = {key for key, group in groups.items() if pointers & set(group.code) or things & self.linked(group, whole=True)}
        whole = [each for each in chain if id(each) in things or self.carried(each) & things or any(
            place.pointer in pointers for place in places_of(each) if place.name is None)]
        if not hit and not whole:
            return None
        hit |= {key for key in groups if key[0] in {each.__name__ for each in whole}}
        links = {link for key in hit for link in self.linked(groups[key])}
        return hit | {key for key, group in groups.items() if self.linked(group) & links}

    def linked(self, group: Group, *, whole: bool = False) -> set[int]:
        """What a group follows. The whole of it names the programs whose memory holds a state too."""
        found = [self.reader.library.find(of) for of in group.links]
        return {id(each) for each in found} | {behind for each in found for behind in self.behind(each, whole=whole)}

    def behind(self, state: Any, *, whole: bool) -> set[int]:
        """Where a state is kept, the record it holds and what it is a copy of."""
        if not (isinstance(state, type) and issubclass(state, words.State)):
            return set()
        kept = [place.program if isinstance(place, InMemory) else place for place in held_in(state)
                if not isinstance(place, InBrowser) and (whole or not isinstance(place, InMemory))]
        return {id(self.reader.library.find(each)) for each in (*kept, state.each, state.copy_of) if each is not None}

    def carried(self, element: Any) -> set[int]:
        """What an element follows with no declaration of its own: its queue, and each state it only writes."""
        found = {id(self.reader.library.find(of)) for name in CARRIES if (of := getattr(element, name, None)) is not None}
        if not issubclass(element, words.Action):
            return found
        read = {link for group in self.reader.groups(element).values() for link in self.linked(group)}
        only = [each for each in self.reader.writes(element) if id(each) not in read]
        return found | {id(each) for each in only} | {one for each in only for one in self.behind(each, whole=True)}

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
    code_paths = [path for path in paths if language_of(path)]
    by_path = changed_symbols_batch(app, code_paths, commit, "HEAD")
    return [f"{path}::{name}" for path in paths
            for name in (by_path.get(path, []) if language_of(path) else [""])]


def changed_for_story(
    app: str,
    story: str,
    since: str | None,
    under: Iterable[str],
) -> tuple[list[str], list[str]]:
    """Every changed symbol across commits carrying `Story: <story>`, plus their short SHAs."""
    commits = story_commits(app, story, since or None)
    if not commits:
        return (changed_since(app, since, under) if since else []), []
    found: list[str] = []
    seen: set[str] = set()
    under_list = list(under)
    unit_cache: dict[tuple[str, bytes], dict[str, list[str]]] = {}
    for sha in commits:
        parents = git(app, "rev-list", "--parents", "-n", "1", sha).split()
        parent = parents[1] if len(parents) > 1 else ""
        paths = git(app, "diff-tree", "--no-commit-id", "--name-only", "-r", sha, "--", *under_list).splitlines()
        code_paths = [path for path in paths if parent and language_of(path)]
        by_path = changed_symbols_batch(app, code_paths, parent, sha, unit_cache=unit_cache)
        for path in paths:
            names = by_path.get(path, []) if parent and language_of(path) else [""]
            for name in names:
                entry = f"{path}::{name}"
                if entry not in seen:
                    seen.add(entry)
                    found.append(entry)
    return found, [sha[:7] for sha in commits]
