"""Lists the cases of a book: every combination its elements declare, and what comes out of each."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import product
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.states import ANSWERED, From, Group, Impossible, Outcome, Value, declared, said

INTERFACES = (words.Operation, words.Screen, words.Interaction)

type Key = tuple[str, str]


@dataclass(frozen=True)
class Row:
    values: tuple[frozenset[str], ...]
    outcome: str


@dataclass(frozen=True)
class Cases:
    element: Any
    varied: dict[Key, Group]
    held: dict[Key, Group]
    total: int
    rows: list[Row]


class Reader:
    """Calls the results of a library's books."""

    def __init__(self, library: Library) -> None:
        self.library = library

    def interfaces(self, book: Book) -> list[Any]:
        return [each for each in book.elements.values()
                if isinstance(each, type) and issubclass(each, INTERFACES) and self.behaviour(each) is not None]

    def behaviour(self, element: Any) -> Any:
        """The element whose `result` says what comes out: this one, or the action it does."""
        found = self.library.find(element)
        if getattr(found, "result", None) is not None:
            return found
        done = getattr(found, "does", None)
        return self.behaviour(done) if done is not None else None

    def chain(self, element: Any) -> Iterator[Any]:
        """The element, what it does, and everything whose outcome it takes."""
        found, behaves = self.library.find(element), self.behaviour(element)
        yield found
        if behaves is not None and behaves is not found:
            yield behaves
        for each in declared(behaves).values():
            if isinstance(each, From):
                yield from self.chain(each.element)

    def groups(self, element: Any) -> dict[Key, Group]:
        """All that can vary in the outcome of an element, through every outcome it takes."""
        behaves = self.behaviour(element)
        if behaves is None:
            raise BookError(f"{self.library.find(element).__name__} gives an outcome to another element and has no result")
        found: dict[Key, Group] = {}
        for name, each in declared(behaves).items():
            if isinstance(each, From):
                if len(each.lost.names) > 1:
                    found[behaves.__name__, name] = each.lost
                found |= self.groups(each.element)
            else:
                found[behaves.__name__, name] = each
        return found

    def outcomes(self, element: Any, given: dict[Key, Value]) -> tuple[Outcome, ...]:
        behaves, sent = self.behaviour(element), dict[str, Any]()
        for name, each in declared(behaves).items():
            value = given.get((behaves.__name__, name))
            if isinstance(each, From) and (value is None or value == ANSWERED):
                came = self.outcomes(each.element, given)
                if isinstance(came[0], Impossible):
                    return came
                came[0].lost = each.lost.names
                sent[name] = came[0]
            else:
                sent[name] = value
        try:
            out = behaves.result(**sent)
        except Exception as error:
            with_these = ", ".join(f"{name} is {said(value)}" for name, value in sent.items())
            raise BookError(f"{behaves.__name__}.result fails when {with_these}: {error}") from error
        out = out if isinstance(out, tuple) else (out,)
        if not all(isinstance(each, Outcome) for each in out):
            raise BookError(f"{behaves.__name__}.result gives {out[0]!r}, and an outcome is an Answer, Shows, GoesTo, Writes or Sends")
        return out

    def cases(self, element: Any, vary: Iterable[Key] | None = None) -> Cases:
        groups = self.groups(element)
        wanted = set(groups if vary is None else vary)
        varied = {key: group for key, group in groups.items() if key in wanted}
        tried = [group.values() if key in varied else group.values()[:1] for key, group in groups.items()]
        rows = list[Row]()
        for values in product(*tried):
            given = dict(zip(groups, values, strict=True))
            out = self.outcomes(element, given)
            if not isinstance(out[0], Impossible):
                rows.append(Row(tuple(frozenset({given[key].name}) for key in varied), "; ".join(str(each) for each in out)))
        held = {key: group for key, group in groups.items() if key not in varied}
        return Cases(self.library.find(element), varied, held, len(rows), merged(rows, len(varied)))

    def showing(self, element: Any, changed: set[Key]) -> set[Key]:
        """The changed declarations that can change what comes out, each with the one other it needs to show, if any."""
        shown = set[Key]()
        for key in changed:
            if self.tells(element, changed, key):
                shown.add(key)
                continue
            others = (other for other in self.groups(element) if other not in changed)
            needed = next((other for other in others if self.tells(element, {key, other}, key)), None)
            if needed is not None:
                shown |= {key, needed}
        return shown

    def tells(self, element: Any, vary: set[Key], key: Key) -> bool:
        """Whether one declaration makes a difference to the outcome while these vary and the rest is normal."""
        found = self.cases(element, vary)
        at = list(found.varied).index(key)
        return any(len(row.values[at]) < len(found.varied[key].names) for row in found.rows)


def merged(rows: list[Row], width: int) -> list[Row]:
    """The rows with each value that changes nothing folded into one row, the last thing declared first."""
    for at in (*reversed(range(width)), *reversed(range(width))):
        folded: dict[tuple[Any, ...], frozenset[str]] = {}
        for row in rows:
            key = (row.values[:at], row.values[at + 1 :], row.outcome)
            folded[key] = folded.get(key, frozenset()) | row.values[at]
        rows = [Row((*before, values, *after), outcome) for (before, after, outcome), values in folded.items()]
    return rows


def names_of(groups: dict[Key, Group]) -> dict[Key, str]:
    """Each thing that varies under its own name, with its element's when two share it."""
    plain = [name for _, name in groups]
    return {(owner, name): name if plain.count(name) == 1 else f"{owner}.{name}" for owner, name in groups}


def cell(group: Group, values: frozenset[str]) -> str:
    here = [name for name in group.names if name in values]
    if len(here) == len(group.names):
        return "any"
    if len(here) > 2 and len(group.names) - len(here) == 1:
        return f"any but {next(name for name in group.names if name not in values)}"
    return " or ".join(f"{name} ({', '.join(group.samples[name])})" if name in group.samples else name for name in here)


def address_of(element: Any) -> str:
    for name in ("typed", "route", "path", "message"):
        if said_there := getattr(element, name, ""):
            return str(said_there)
    return ""


def listing(found: Cases) -> str:
    """The cases of one element as a table a person reads."""
    names = names_of({**found.varied, **found.held})
    head = [names[key] for key in found.varied]
    body = [[cell(group, values) for group, values in zip(found.varied.values(), row.values, strict=True)] for row in found.rows]
    wide = [max(len(line[at]) for line in [head, *body]) for at in range(len(head))]
    apart = "1 case" if len(found.rows) == 1 else f"{len(found.rows)} cases from {found.total} combinations"
    lines = [f"{found.element.__name__}  {address_of(found.element)}  ({apart})"]
    if found.held:
        lines.append("  held: " + ", ".join(f"{names[key]} {group.names[0]}" for key, group in found.held.items()))
    for said_here, outcome in [(head, "what comes out"), *zip(body, [row.outcome for row in found.rows], strict=True)] if head else [
        ([], row.outcome) for row in found.rows]:
        lines.append("  " + "  ".join([*(text.ljust(size) for text, size in zip(said_here, wide, strict=True)), outcome]))
    return "\n".join(lines)
