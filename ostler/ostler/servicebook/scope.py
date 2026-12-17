"""What a change of the code reaches in a book: the cases it changes, and the journeys that play them."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, FunctionType
from typing import Any

from ostler.servicebook import proving, words
from ostler.servicebook.cases import Key, Reader, listing
from ostler.servicebook.changes import Changes, changed_since
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.stamping import code_of


@dataclass
class Reach:
    """The surfaces a change reaches, each with what varies because of it."""

    surfaces: list[tuple[Any, Iterable[Key]]] = field(default_factory=list)
    same: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)


def reach(reader: Reader, opened: list[Book], changed: list[str], *, since: str | None, app: str | None) -> Reach:
    """Every surface of the books, or the ones a change of the code or of named elements reaches."""
    if since and not app:
        raise BookError("--since reads the code: give its root with --app")
    interfaces = [each for book in opened for each in reader.interfaces(book)]
    if not changed and not since:
        return Reach([(each, reader.groups(each)) for each in interfaces])
    if app and since:
        changed = [*changed, *changed_since(app, since, sorted({str(book.service.app) for book in opened}))]
    changes = Changes(reader, interfaces, code_of(opened[0], app) if app else None)
    found = Reach(changed=changed)
    pointers, things = set[str](), set[int]()
    for one in changed:
        landed, named = (changes.landing(one), set[int]()) if "::" in one else (set[str](), changes.things(one))
        pointers, things = pointers | landed, things | named
        if not landed and not named:
            found.lost.append(one)
    found.lost = [one for one in found.lost if not one.endswith("::") or not any(
        each.startswith(one) and each not in found.lost for each in changed)]
    for each in interfaces:
        vary = changes.vary(each, pointers, things)
        if vary is None:
            continue
        shown = reader.showing(each, vary)
        if vary and not shown:
            found.same.append(each.__name__)
        else:
            found.surfaces.append((each, shown))
    return found


def affected(library: Library, book: Book, *, app: str | None, since: str | None, out: str | None) -> int:
    """Write the journeys a change of the code reaches, and the cases each surface it reaches has, for a play to select from."""
    if not app or not since:
        raise BookError("affected reads the code that changed: give --app and --since")
    reader = Reader(library)
    found = reach(reader, [book], [], since=since, app=app)
    surfaces = {id(each) for each, _ in found.surfaces}
    journeys = [each.__name__ for each in [*book.of(words.Journey), *book.of(words.Promise)]
                if surfaces & {id(step) for step in stepped(each)}]
    listings = [listing(reader.cases(each, shown), {}) for each, shown in found.surfaces]
    reason = "; ".join(f"no declaration names {one.removesuffix('::')}" for one in found.lost)
    plan = "whole" if found.lost else "partial" if journeys or found.surfaces else "none"
    report = {
        "plan": plan,
        "only": [],
        "by_journey": journeys,
        "reason": reason,
        "owed": [reason] if reason else [],
        "reached": {"calls": len(found.surfaces), "journeys": len(journeys), "causes": []},
        "uncovered": [],
        "untested": [each.__name__ for each, _ in found.surfaces if not any(
            id(each) in {id(step) for step in stepped(journey)} for journey in [*book.of(words.Journey), *book.of(words.Promise)])],
        "cases": listings,
        "diff": {"app_files": len({one.partition("::")[0] for one in found.changed})},
    }
    folder = Path(out) if out else Path.cwd()
    folder.mkdir(parents=True, exist_ok=True)
    written = folder / f"{book.service.name}-affected.json"
    written.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(*listings, sep="\n\n")
    print(f"journeys to play: {', '.join(journeys) or 'none'}")
    print(f"written: {written}")
    return 0


def stepped(journey: Any) -> Iterator[Any]:
    """Every element a journey's steps name, through the fixtures it calls."""
    seen = set[int]()
    for each in _named(journey.steps, seen):
        yield each


def _named(function: Any, seen: set[int]) -> Iterator[Any]:
    if not isinstance(function, FunctionType) or id(function) in seen:
        return
    seen.add(id(function))
    for name in _names(function.__code__):
        value = function.__globals__.get(name)
        if isinstance(value, proving.Fixture):
            yield from _named(value.steps, seen)
        elif isinstance(value, type) and issubclass(value, words.Element):
            yield value


def _names(code: CodeType) -> Iterator[str]:
    yield from code.co_names
    for each in code.co_consts:
        if isinstance(each, CodeType):
            yield from _names(each)
