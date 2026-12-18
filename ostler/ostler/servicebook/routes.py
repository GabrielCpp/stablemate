"""Says which entry points, of any book of a repository, bring a state to each value it permits."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from typing import Any, TypeGuard

from ostler.servicebook import proving, words
from ostler.servicebook.cases import APART, Key, Reader
from ostler.servicebook.conditions import StateValue
from ostler.servicebook.states import Answer, Condition, GoesTo, Group, Newest, Sends, Shows, Value, Writes, said

UNTESTED = f"{APART}: no entry point brings it about"
START = "where it starts"

type Steps = list[Any]
type Moves = dict[int, tuple[Any, set[str]]]


def is_record(value: Any) -> TypeGuard[type[words.Record]]:
    return isinstance(value, type) and issubclass(value, words.Record)


def identity(value: Any) -> bool:
    """Whether a field is the one that tells a record from the others of its kind."""
    owner = value.owner if isinstance(value, words.Field) else None
    if not is_record(owner):
        return False
    return value.name == "id" or ("id" not in owner.fields() and owner.unique == (value.name,))


def ids_in(value: Any) -> Iterator[words.Field]:
    """Every id inside what a caller gets: one a result names, and the id of each record of a list."""
    if identity(value):
        yield value
    elif isinstance(value, Value) and isinstance(value.group, Newest) and value.name in value.group.names[:4] and value != "none":
        yield from ids_in(getattr(value.group.of, "each", None))
    elif is_record(value):
        yield from (each for each in value.fields().values() if identity(each))
    elif isinstance(value, words.Listed):
        yield from ids_in(value.of)
    elif isinstance(value, dict | list | tuple):
        for each in value.values() if isinstance(value, dict) else value:
            yield from ids_in(each)


def taken_by(surface: Any) -> list[words.Field]:
    """The ids a caller must hold before it asks."""
    return [each for each in (getattr(surface, "takes", None) or {}).values() if identity(each)]


class Routes:
    """What each surface of the repository writes, sends and gives, read from the books' own results."""

    def __init__(self, reader: Reader, modules: Iterable[str]) -> None:
        self.reader = reader
        self.writers: dict[tuple[int, str], Moves] = defaultdict(dict)
        self.senders: dict[int, dict[int, Any]] = defaultdict(dict)
        self.givers: dict[words.Field, dict[int, Any]] = defaultdict(dict)
        self.kept: dict[type, dict[int, Any]] = defaultdict(dict)
        self.fixtures: dict[int, list[proving.Fixture]] = defaultdict(list)
        for module in modules:
            book = reader.library.book(module)
            for fix in book.having(proving.Fixture):
                target = reader.library.find(fix.record)
                self.fixtures[id(target)].append(fix)
            for surface in reader.interfaces(book):
                self._read(surface)

    def _read(self, surface: Any) -> None:
        groups, find = self.reader.groups(surface), self.reader.library.find
        rows, _ = self.reader.rows(surface, frozenset(groups))
        for row in rows:
            if not all(values - set(group.failures) for group, values in zip(groups.values(), row.values, strict=True)):
                continue
            for each in row.out:
                if isinstance(each, Writes):
                    state = find(each.state)
                    _, before = self.writers[id(state), each.now].setdefault(id(surface), (surface, set()))
                    for group, values in zip(groups.values(), row.values, strict=True):
                        if any(find(of) is state for of in group.links):
                            before |= values & set(state.permitted)
                    if state.each:
                        self.kept[find(state.each)][id(state)] = state
                elif isinstance(each, Sends):
                    self.senders[id(find(each.given[0]))][id(surface)] = surface
                elif isinstance(each, Answer | Shows | GoesTo):
                    for given in ids_in((*each.given, each.fields)):
                        self.givers[given][id(surface)] = surface

    def to(self, state: Any, value: str, seen: frozenset[str] = frozenset()) -> list[Steps]:
        """Each way to one value of a state: the entry points in the order they run."""
        found = list[Steps]()
        for writer, before in self.writers[id(state), value].values() if value not in seen else ():
            own = [each for each in taken_by(writer) if state.each and each.owner is self.reader.library.find(state.each)]
            first: Steps = []
            if own:
                ways = [self.to(state, each, seen | {value}) for each in state.permitted if each in before]
                first = min((way for each in ways for way in each), key=len, default=first) if all(ways) else first
            for field in taken_by(writer):
                if (first or field not in own) and not any(self._holds(step, field) for step in first):
                    first = [*first, *self._fetch(field, made=bool(first) and field in own)]
            senders = [[each] for each in self.senders[id(writer)].values()]
            asked = [] if senders and issubclass(writer, words.Heard) else [[]]
            found += [[*first, *sender, writer] for sender in [*asked, *senders]]
        return found

    def _holds(self, step: Any, field: words.Field) -> bool:
        return field in taken_by(step) or id(step) in self.givers[field]

    def _fetch(self, field: words.Field, *, made: bool = False) -> Steps:
        """The steps after which a caller holds an id: make the record, then read the id where making it does not say it."""
        givers = list(self.givers[field].values())
        if made:
            return givers[:1]
        new = [way for state in self.kept[field.owner or object].values() for value in state.permitted
               for writer, _ in self.writers[id(state), value].values() if field not in taken_by(writer)
               for way in self.to(state, value) if way[-1] is writer]
        said_so = [way for way in new if any(id(step) in self.givers[field] for step in way)]
        if said_so or not new:
            return min(said_so, key=len, default=givers[:1])
        return [*min(new, key=len), *givers[:1]]

    def states(self, surfaces: Iterable[tuple[Any, Iterable[Key]]]) -> list[Any]:
        """Every state behind what varies in some surfaces."""
        found = {}
        for surface, varied in surfaces:
            groups = self.reader.groups(surface)
            for of in (self.reader.library.find(of) for key in varied for of in groups[key].links):
                if isinstance(of, type) and issubclass(of, words.State):
                    found[id(of)] = of
        return list(found.values())

    def told(self, state: Any) -> dict[str, str]:
        """What brings a state to each value, in words."""
        ways = {value: "; or ".join(dict.fromkeys(self._told(each) for each in self.to(state, value))) for value in state.permitted}
        flag = state.copy_of
        if isinstance(flag, words.Flag):
            ways |= {value: f"{flag.name} turned {value}" for value in ("on", "off") if value in ways}
        record_fixtures = self.fixtures.get(id(state), []) + (self.fixtures.get(id(self.reader.library.find(state.each)), []) if state.each else [])
        left = [value for value, found in ways.items() if not found]
        start = state.starts or (left[0] if len(left) == 1 and not isinstance(flag, words.Flag) else "")
        fixture_note = f"fixture {record_fixtures[0].__name__}" if record_fixtures else ""
        return {value: found or (START if value == start else fixture_note or UNTESTED) for value, found in ways.items()}

    def untested(self, surface: Any) -> dict[Key, set[str]]:
        """The values of a surface's groups that only a failure, or time, brings about."""
        return {key: {*group.failures, *self._unmet(group)} for key, group in self.reader.groups(surface).items()}

    def _unmet(self, group: Group) -> set[str]:
        if isinstance(group, Condition):
            unmet: set[str] = set()
            for val_name, proof in group.bindings.items():
                if isinstance(proof, (words.Actor, proving.Fixture, proving.FixtureCall, words.Field, Group)):
                    continue
                if isinstance(proof, words.Unseen):
                    continue
                if isinstance(proof, StateValue):
                    owner = self.reader.library.find(getattr(proof.owner, "owner", None) or proof.owner)
                    if isinstance(owner, type) and issubclass(owner, words.State):
                        if self.told(owner).get(proof.name) == UNTESTED:
                            unmet.add(val_name)
                    continue
                if proof is None:
                    unmet.add(val_name)
            return unmet
        states = [each for each in map(self.reader.library.find, group.links) if isinstance(each, type) and issubclass(each, words.State)]
        return {value for state in states for value, found in self.told(state).items() if found == UNTESTED}

    def listing(self, states: Iterable[Any]) -> Iterator[str]:
        for state in states:
            yield from (f"  {state.__name__} {value}: {found}" for value, found in self.told(state).items())

    def ids(self, surfaces: Iterable[Any]) -> Iterator[str]:
        """Which answers give each id that some surfaces take."""
        takers = defaultdict[words.Field, list[str]](list)
        for surface in surfaces:
            for field in taken_by(surface):
                takers[field].append(surface.__name__)
        for field, names in takers.items():
            givers = " or ".join(self._named(each) for each in self.givers[field].values())
            yield f"  {said(field)}, taken by {', '.join(names)}: {f'given by {givers}' if givers else 'no answer of any book gives it'}"

    def _told(self, steps: Steps) -> str:
        parts = list[str]()
        for at, step in enumerate(steps):
            held = [(field, next((each for each in steps[:at] if self._holds(each, field)), None)) for field in taken_by(step)]
            links = [f"{said(field)} of {giver.__name__}" for field, giver in held if giver]
            parts.append(f"{self._named(step)}{f' with the {" and the ".join(links)}' if links else ''}")
        return ", then ".join(parts)

    def _named(self, surface: Any) -> str:
        return f"{surface.__name__} of {self.reader.library.home(surface).service.name}"
