"""Lists the cases of a book: every combination its elements declare, and what comes out of each."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import product
from math import prod
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.states import ANSWERED, From, Gives, Group, Impossible, Outcome, Value, Writes, declared, said

INTERFACES = (words.Operation, words.Screen, words.Interaction)

APART = "described, not tested directly"

type Key = tuple[str, str]


@dataclass(frozen=True)
class Row:
    values: tuple[frozenset[str], ...]
    out: tuple[Outcome, ...]

    @property
    def outcome(self) -> str:
        return "; ".join(dict.fromkeys(str(each) for each in self.out))


@dataclass(frozen=True)
class Cases:
    element: Any
    varied: dict[Key, Group]
    held: dict[Key, Group]
    total: int
    rows: list[Row]


class Came:
    """What an element below gave, as `result` sees it. It keeps whether `result` looked at it."""

    def __init__(self, reader: Reader, link: From, out: tuple[Outcome, ...], lost: bool = False) -> None:
        self._reader, self._link, self._out, self._lost, self._looked = reader, link, out, lost, False

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        self._looked = True
        return getattr(self._out[0], name)

    def __eq__(self, other: object) -> bool:
        self._looked = True
        here = self._out[0]
        if isinstance(here, Gives) and here.called == other:
            return True
        allowed = {*self._link.lost.names[1:], *self._reader.names(self._link.element)}
        if other not in allowed:
            raise ValueError(f"{self._link.name} is compared with {other!r}, and it is one of: {', '.join(sorted(allowed)) or 'nothing'}")
        return False

    def __hash__(self) -> int:
        return hash(self._out)

    def __str__(self) -> str:
        return str(self._out[0])

    def handed_on(self) -> Outcome:
        self._looked = True
        return self._out[0]

    def effects(self) -> tuple[Outcome, ...]:
        """What else it did, when `result` looked at it."""
        return self._out[1:] if self._looked else ()


class Reader:
    """Calls the results of a library's books, the layer below first."""

    def __init__(self, library: Library) -> None:
        self.library = library
        self.known: dict[tuple[int, frozenset[Key]], tuple[list[Row], int]] = {}
        self.given: dict[int, set[str]] = {}

    def interfaces(self, book: Book) -> list[Any]:
        return [each for each in book.elements.values()
                if isinstance(each, type) and issubclass(each, INTERFACES) and getattr(each, "result", None) is not None]

    def chain(self, element: Any) -> Iterator[Any]:
        """The element, and everything below it whose outcome or state it takes."""
        found = self.library.find(element)
        yield found
        for each in declared(found).values():
            if isinstance(each, From):
                yield from self.chain(each.element)

    def groups(self, element: Any) -> dict[Key, Group]:
        """All that can vary in the outcome of an element, through every outcome it takes."""
        found = self.library.find(element)
        if self.outside(found):
            return {}
        if getattr(found, "result", None) is None:
            raise BookError(f"{found.__name__} gives an outcome to another element and has no result")
        groups: dict[Key, Group] = {}
        for name, each in declared(found).items():
            if isinstance(each, Group):
                groups[found.__name__, name] = each
            elif each.state or len(each.lost.names) > 1:
                groups[found.__name__, name] = each.lost
            if isinstance(each, From) and not each.state:
                groups |= self.groups(each.element)
        return groups

    def outside(self, found: Any) -> bool:
        """Whether an element only answers or fails: a place, or a vendor's operation whose book gives no result."""
        if getattr(found, "result", None) is not None:
            return False
        return issubclass(found, words.Resource) or self.library.home(found).vendor

    def names(self, element: Any) -> set[str]:
        """Every name an action gives, over all its combinations."""
        found = self.library.find(element)
        if id(found) not in self.given:
            rows, _ = self.rows(found, frozenset(self.groups(found)))
            self.given[id(found)] = {row.out[0].called for row in rows if isinstance(row.out[0], Gives)}
        return self.given[id(found)]

    def writes(self, element: Any) -> list[Any]:
        """Every state that moves when an element runs, whatever the layer that moves it."""
        rows, _ = self.rows(element, frozenset(self.groups(element)))
        return list({id(each.state): each.state for row in rows for each in row.out if isinstance(each, Writes)}.values())

    def rows(self, element: Any, vary: frozenset[Key]) -> tuple[list[Row], int]:
        """The cases of one element, a value for each of its groups in order, and how many combinations they fold."""
        found, groups = self.library.find(element), self.groups(element)
        if self.outside(found):
            return [Row((), (Gives(ANSWERED),))], 1
        known = id(found), frozenset(vary & groups.keys())
        if known not in self.known:
            here = {key: frozenset(group.names if key in vary else group.names[:1]) for key, group in groups.items()}
            told = [row for parts in product(*self.parts(found, here, vary)) if (row := self.told(found, here, parts))]
            self.known[known] = merged(told, len(groups)), sum(prod(len(each) for each in row.values) for row in told)
        return self.known[known]

    def parts(self, found: Any, here: dict[Key, frozenset[str]], vary: frozenset[Key]) -> Iterator[list[tuple[dict[Key, frozenset[str]], Any]]]:
        """For each thing an element declares, every value it can take with what that fixes below."""
        for name, each in declared(found).items():
            own = (found.__name__, name)
            group = each if isinstance(each, Group) else each.lost
            mine = [value for value in group.values() if value.name in here.get(own, (ANSWERED,))]
            if isinstance(each, Group) or each.state:
                yield [({own: frozenset({value.name})}, value) for value in mine]
                continue
            below = list(self.groups(each.element))
            rows, _ = self.rows(each.element, vary)
            if issubclass(self.library.find(each.element), INTERFACES):
                rows = merged([replace(row, out=row.out[:1]) for row in rows], len(below))
            fixed = {own: frozenset({ANSWERED})} if own in here else {}
            yield [({**fixed, **dict(zip(below, row.values, strict=True))}, Came(self, each, row.out)) for row in rows] + [
                ({own: frozenset({value.name})}, Came(self, each, (Gives(value.name),))) for value in mine if value.name != ANSWERED]

    def told(self, found: Any, here: dict[Key, frozenset[str]], parts: tuple[tuple[dict[Key, frozenset[str]], Any], ...]) -> Row | None:
        """What comes out of one choice of values, or None when they never meet."""
        fixed = dict(here)
        for held, _ in parts:
            fixed |= {key: fixed[key] & values for key, values in held.items()}
        if not all(fixed.values()):
            return None
        sent = {name: value if isinstance(value, Value) else Came(self, value._link, value._out)
                for name, (_, value) in zip(declared(found), parts, strict=True)}
        out = self.called(found, sent)
        if isinstance(out[0], Impossible):
            return None
        carried = [each for came in sent.values() if isinstance(came, Came) for each in came.effects()]
        return Row(tuple(fixed.values()), (out[0], *carried, *out[1:]))

    def called(self, found: Any, sent: dict[str, Any]) -> tuple[Outcome, ...]:
        try:
            out = found.result(**sent)
        except Exception as error:
            with_these = ", ".join(f"{name} is {said(value)}" for name, value in sent.items())
            raise BookError(f"{found.__name__}.result fails when {with_these}: {error}") from error
        given = tuple(each.handed_on() if isinstance(each, Came) else each for each in (out if isinstance(out, tuple) else (out,)))
        if wrong := misplaced(found, given):
            raise BookError(f"{found.__name__}.result {wrong}")
        return given

    def cases(self, element: Any, vary: Iterable[Key] | None = None) -> Cases:
        groups = self.groups(element)
        wanted = frozenset(groups if vary is None else vary)
        rows, total = self.rows(element, wanted)
        at = [place for place, key in enumerate(groups) if key in wanted]
        return Cases(self.library.find(element), {key: group for key, group in groups.items() if key in wanted},
                     {key: group for key, group in groups.items() if key not in wanted}, total,
                     [replace(row, values=tuple(row.values[place] for place in at)) for row in rows])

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
        return any(one.outcome != other.outcome and all(
            place == at or mine & theirs for place, (mine, theirs) in enumerate(zip(one.values, other.values, strict=True)))
            for number, one in enumerate(found.rows) for other in found.rows[:number])


def misplaced(found: Any, out: tuple[Any, ...]) -> str | None:
    """Why this element may not give what its result gave, or None."""
    if not all(isinstance(each, Outcome) for each in out):
        return f"gives {out[0]!r}, and an outcome is one of the words a book imports for it"
    if isinstance(out[0], Impossible):
        return None
    if issubclass(found, words.Action) is not isinstance(out[0], Gives):
        return f"gives '{out[0]}': an action gives a name with `Gives`, and a surface says what its caller gets"
    for each in out:
        if isinstance(each, Writes) and not issubclass(found, words.Action):
            return f"writes {said(each.state)}: only an action writes a state"
        if isinstance(each, Writes) and each.now not in getattr(each.state, "permitted", ()):
            return f"writes {each.now!r}, which {said(each.state)} does not permit"
    return None


def merged(rows: list[Row], width: int) -> list[Row]:
    """The rows with each value that changes nothing folded into one row, the last thing declared first."""
    size = len(rows) + 1
    while len(rows) < size:
        size = len(rows)
        for at in reversed(range(width)):
            folded: dict[tuple[Any, ...], Row] = {}
            for row in rows:
                key = (row.values[:at], row.values[at + 1 :], row.outcome)
                same = folded.get(key)
                values = row.values[at] if same is None else same.values[at] | row.values[at]
                folded[key] = Row((*key[0], values, *key[1]), row.out if same is None else same.out)
            rows = list(folded.values())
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


ADDRESSES = ((words.Command, "typed"), (words.Endpoint, "route"), (words.Rpc, "method"), (words.Screen, "path"), (words.Heard, "message"))


def address_of(element: Any) -> str:
    return next((str(getattr(element, name)) for kind, name in ADDRESSES if isinstance(element, type) and issubclass(element, kind)), "")


def tested(found: Cases, untested: Mapping[Key, set[str]]) -> list[tuple[Row, bool]]:
    """Each case, and whether a test can bring it about."""
    return [(row, all(values - untested.get(key, set()) for key, values in zip(found.varied, row.values, strict=True)))
            for row in found.rows]


def listing(found: Cases, untested: dict[Key, set[str]]) -> str:
    """The cases of one element as a table a person reads, those nothing brings about under a line of their own."""
    names = names_of({**found.varied, **found.held})
    head = [names[key] for key in found.varied]
    body = [[cell(group, values) for group, values in zip(found.varied.values(), row.values, strict=True)] for row in found.rows]
    wide = [max(len(line[at]) for line in [head, *body]) for at in range(len(head))]
    apart = "1 case" if len(found.rows) == 1 else f"{len(found.rows)} cases from {found.total} combinations"
    lines = [f"{found.element.__name__}  {address_of(found.element)}  ({apart})"]
    if found.held:
        lines.append("  held: " + ", ".join(f"{names[key]} {group.names[0]}" for key, group in found.held.items()))
    drawn = ["  " + "  ".join([*(text.ljust(size) for text, size in zip(line, wide, strict=True)), outcome])
             for line, outcome in [(head, "what comes out"), *zip(body, [row.outcome for row in found.rows], strict=True)]]
    direct = [kept for _, kept in tested(found, untested)]
    lines += [*(drawn[:1] if head else []), *(line for line, kept in zip(drawn[1:], direct, strict=True) if kept)]
    if not all(direct):
        lines += [f"  {APART}", *(line for line, kept in zip(drawn[1:], direct, strict=True) if not kept)]
    return "\n".join(lines)
