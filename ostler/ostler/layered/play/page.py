"""One page as the book says it: what it remembers, what it runs, and what each act of a person changes."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode

from ostler import words
from ostler.layered import wiring
from ostler.layered.links import blank, inputs, many, root, said
from ostler.layered.play.asking import taken_in
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.expecting import shows_of
from ostler.layered.play.companies import Reply
from ostler.layered.play.memory import Memory
from ostler.layered.play.running import run
from ostler.layered.play.showing import Told, as_text, facts, filled, freed, holds, listed, part

RUNS = (words.Runs, words.Loads)
MISSING = object()


@dataclass
class Event:
    """One thing a person does. A part of a list is named by the row it stands in."""

    what: str
    part: Any = None
    row: Any = None
    value: Any = None
    why: str = ""
    told: dict[Any, Any] = field(default_factory=dict)


@dataclass
class Pending:
    run: Any
    end: Any
    on: dict[Any, Any]
    item: Any


class Sheet:
    def __init__(self, ns: dict[str, Any], memory: Memory) -> None:
        self.ns, self.memory = ns, memory
        self.entry: Any = None
        self.ended: list[tuple[str, str]] = []

    def open(self, entry: Any, sends: dict[str, Any]) -> None:
        """Starts the page anew. A reload does the same."""
        self.entry, self.sends = entry, sends
        self.named = {name: value for kind in reversed(entry.__mro__) for name, value in vars(kind).items() if name[0] != "_"}
        self.held: dict[tuple[Any, Any], Any] = {}
        self.own: dict[tuple[Any, Any], Any] = {}
        self.ends: dict[Any, Any] = {}
        self.brought: list[Any] = []
        self.pending: list[Pending] = []
        self.focus: tuple[Any, Any, str | None] | None = None
        self.given, wrong = taken_in(entry.takes or {}, sends)
        if wrong is not None:
            raise Unsaid(f"what {entry.__name__} shows when it ends in {wrong.__name__} before it opens")
        for core, lets in wiring.gates(self.ns, entry):
            end = run(core, self.given, self.memory)
            if type(end) is not lets:
                self.turned_away(end)
                return
            self.brought.insert(0, end)
            self.given.update(vars(end))
        for each in self.named.values():
            if isinstance(each, words.Loads):
                self.start(each, None, {})

    def turned_away(self, end: Any) -> None:
        shows = shows_of(self.ns, self.entry, type(end))
        goes = next((one for one in shows if isinstance(one, words.Goes)), None)
        if goes is None:
            raise Unsaid(f"what {self.entry.__name__} shows when its door ends in {type(end).__name__}")
        self.ended.append((self.entry.__name__, type(end).__name__))
        self.brought.insert(0, end)
        self.go(goes, None)

    @property
    def address(self) -> str:
        path = self.entry.address
        for name in blank(path):
            path = path.replace("{" + name + "}", quote(as_text(self.sends[name]), safe=""))
        asked = {name: as_text(self.sends[name]) for name, source in (self.entry.takes or {}).items()
                 if isinstance(source, words.From) and source.of[0] == "query" and self.sends.get(name) is not None}
        return path + (f"?{urlencode(asked)}" if asked else "")

    @property
    def waiting(self) -> bool:
        return bool(self.pending)

    def told(self, item: Any = None) -> Told:
        held = {name: self.held_value(value, item) for name, value in self.named.items()
                if isinstance(value, words.Held) and (item is not None or not isinstance(value.k.get("per"), words.Field))}
        return Told(self.brought, {**held, **self.given}, self.memory, item, freed(self.entry))

    def held_key(self, held: Any, item: Any) -> tuple[Any, Any]:
        per = held.k.get("per")
        return held, part(item, per) if isinstance(per, words.Field) else None

    def held_value(self, held: Any, item: Any) -> Any:
        starts = held.k.get("starts")
        kept = self.held.get(self.held_key(held, item), MISSING)
        if kept is not MISSING:
            return kept
        return self.value(starts, item) if isinstance(starts, words.Field) else starts

    def value(self, wanted: Any, item: Any = None) -> Any:
        """What a word of the page stands for now."""
        if isinstance(wanted, words.Held):
            return self.held_value(wanted, item)
        if isinstance(wanted, words.Field):
            own = self.own.get((root(wanted), key_of(item, wanted)), MISSING)
            return self.told(item).field(wanted) if own is MISSING else own
        if isinstance(wanted, words.Exact):
            return filled(wanted.of[0], self.told(item))
        if isinstance(wanted, str):
            return filled(wanted, self.told(item))
        if isinstance(wanted, words.Reading):
            return self.reading(wanted, item)
        if callable(wanted) and hasattr(wanted, "__code__"):
            told = self.told(item)
            return wanted(**{name: told.name(name) for name in wanted.__code__.co_varnames[: wanted.__code__.co_argcount]})
        if wanted is None or isinstance(wanted, (bool, int, float)):
            return wanted
        raise Unsaid(f"a page that reads {type(wanted).__name__}")

    def reading(self, asked: Any, item: Any) -> Any:
        of = asked.of
        name = asked.name
        if name == "waiting" and isinstance(of, RUNS):
            return any(one.run is of for one in self.pending)
        if name == "gives":
            end, (result, more) = self.ends.get(of), asked.a
            return isinstance(end, result) and all(getattr(end, fact) == self.value(value, item) for fact, value in more.items())
        if isinstance(of, words.Reading) and of.name == "result":
            return getattr(self.ends[of.of], name) if of.of in self.ends else None
        if name in ("and", "or"):
            left = bool(self.value(of, item))
            return left if left is (name == "or") else bool(self.value(asked.a[0], item))
        if name == "visible" and of is words.window:
            return True
        value = self.value(of, item)
        if name == "not":
            return not value
        if name == "empty":
            return not value
        if name == "count":
            return len(listed(value))
        if name == "changed":
            return value != getattr(of, "k", {}).get("starts")
        sides = {"is": lambda a, b: a == b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
                 ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
        if name not in sides:
            raise Unsaid(f"a page that reads `{name}`")
        return sides[name](value, self.value(asked.a[0], item))

    def rows(self, wanted: Any) -> list[Any]:
        """The rows of the last list. A record that came alone later takes the place of its own row."""
        order: list[str] = []
        if isinstance(wanted, words.Listed):
            if set(wanted.k) - {"by", "ties"}:
                raise Unsaid(f"a list of a page with {', '.join(sorted(set(wanted.k) - {'by', 'ties'}))}")
            order = [one for one in many(wanted.k.get("by")) if one != "as given"]
            wanted = wanted.of[0]
        if isinstance(wanted, words.Field):
            wanted = wanted.of[0] if self.brings(wanted) else wanted
        if isinstance(wanted, list):
            rows = self.latest(wanted[0])
        else:
            rows = listed(self.value(wanted) or [])
        for one in reversed(order):
            name, _, way = str(one).partition(" ")
            rows = sorted(rows, key=lambda row, name=name: self.memory.draws.own(getattr(row, name)), reverse=way == "down")
        return rows

    def brings(self, wanted: Any) -> bool:
        """Whether an end holds this list itself, and not inside a record."""
        return isinstance(wanted.of[0], list) and any(
            declared is wanted for end in self.brought for declared in facts(type(end)).values())

    def latest(self, record: Any) -> list[Any]:
        newer: dict[Any, Any] = {}
        for end in self.brought:
            for name, declared in facts(type(end)).items():
                kind = root(declared).of[0] if isinstance(declared, words.Field) and root(declared).of else declared
                if kind is record:
                    alone = getattr(end, name)
                    newer.setdefault(key_of(alone), alone)
                elif isinstance(kind, list) and kind[0] is record:
                    return [newer.get(key_of(row), row) for row in listed(getattr(end, name))]
        raise Unsaid(f"a list of {record.__name__}, which no end holds")

    def start(self, wanted: Any, item: Any, on: dict[Any, Any]) -> None:
        if any(one.run is wanted for one in self.pending) and wanted.k.get("overlap") == "first":
            return
        core, with_ = wanted.of[0], wanted.k.get("with_") or {}
        froms = {name: source for name, source in with_.items() if isinstance(source, words.From)}
        sends = {name: self.held_value(self.named[source.k.get("name", name)], item) for name, source in froms.items()}
        given, wrong = taken_in(froms, sends)
        if wrong is not None:
            self.end(Pending(wanted, wrong(), on, item))
            return
        for name in inputs(core):
            if name not in given and name in with_:
                given[name] = self.value(with_[name], item)
            elif name not in given:
                given.update(self.found(core, name, item))
        self.pending.append(Pending(wanted, run(core, given, self.memory), on, item))

    def found(self, core: Any, name: str, item: Any) -> dict[str, Any]:
        """An input nobody handed over: of the address, of the page, or of the row."""
        if name in self.given:
            return {name: self.given[name]}
        if isinstance(self.named.get(name), words.Held):
            return {name: self.held_value(self.named[name], item)}
        asked = said(core).get(name)
        return {name: self.value(asked, item)} if isinstance(asked, words.Field) and item is not None and holds(item, asked) else {}

    def finish(self) -> None:
        while self.pending:
            self.end(self.pending.pop(0))

    def end(self, came: Pending) -> None:
        self.ends[came.run] = came.end
        self.ended.append((self.entry.__name__, type(came.end).__name__))
        if vars(came.end):
            self.brought.insert(0, came.end)
        if isinstance(came.run, words.Loads):
            self.own.clear()
        self.follow(came.on.get(type(came.end)), came.item, None, {})

    def act_for(self, event: Event) -> Any:
        """The first act that fits what the person does."""
        for act in many(getattr(self.entry, "acts", None)):
            what = {"check": "press"}.get(event.what, event.what)
            if act.of[0] is event.part and act.of[1] == what and (what != "key" or act.k.get("key") == event.value):
                if act.k.get("when") is None or self.value(act.k["when"], event.row):
                    return act
        return None

    def do(self, event: Event) -> None:
        bound = event.part.of[0] if event.part.of else None
        if event.what == "type" and isinstance(bound, words.Held):
            self.held[self.held_key(bound, event.row)] = event.value
        act = self.act_for(event)
        if act is not None:
            self.follow(act.k.get("does"), event.row, event.value, act.k.get("on") or {})
        elif event.what == "press" and isinstance(event.part.k.get("goes"), words.Goes):
            self.go(event.part.k["goes"], event.row)

    def follow(self, does: Any, item: Any, brings: Any, on: dict[Any, Any]) -> None:
        for one in many(does):
            if isinstance(one, RUNS):
                self.start(one, item, on)
            elif isinstance(one, words.Sets):
                self.sets(one, item, brings)
            elif isinstance(one, words.Clears):
                self.clears(one.of[0], item)
            elif isinstance(one, words.Focus):
                self.focus = (one.of[0], item, one.k.get("select"))
            elif isinstance(one, words.Goes):
                self.go(one, item)
            else:
                raise Unsaid(f"an act that does {type(one).__name__}")

    def sets(self, one: Any, item: Any, brings: Any) -> None:
        target = one.of[0]
        if "back" in one.k:
            raise Unsaid("a value that is set back by itself")
        now = self.value(target, item)
        value = self.value(one.k["to"], item) if "to" in one.k else (not now if isinstance(now, bool) else brings)
        if isinstance(target, words.Held):
            self.held[self.held_key(target, item)] = value
        else:
            self.own[root(target), key_of(item, target)] = value

    def clears(self, target: Any, item: Any) -> None:
        if isinstance(target, words.Held):
            self.held.pop(self.held_key(target, item), None)
        else:
            self.ends.pop(target, None)

    def go(self, goes: Any, item: Any) -> None:
        to = goes.of[0]
        pages = [one for one in wiring.sub_of(self.ns, words.Screen) if to in (one, one.address)]
        if not pages or set(goes.k) - {"with_", "query", "history", "part"}:
            raise Unsaid("a link that leaves the app or opens another tab")
        asked = {**(goes.k.get("with_") or {}), **(goes.k.get("query") or {})}
        if "part" in goes.k and pages[0] is self.entry and not asked:
            return
        resolved = {name: self.value(value, item) for name, value in asked.items()}
        if pages[0] is self.entry and resolved == self.sends:
            return
        self.open(pages[0], resolved)


def key_of(item: Any, wanted: Any = None) -> Any:
    """What tells one row from another: its unique field, or the first one the app draws."""
    if item is None:
        return None
    pairs = item.fields if isinstance(item, Reply) else list(own_fields(item))
    for fact in ("unique", "drawn"):
        for field_, value in pairs:
            if root(field_).k.get(fact):
                return value
    return tuple(as_text(value) for _, value in pairs)


def own_fields(item: Any) -> Iterator[tuple[Any, Any]]:
    for name, declared in vars(type(item)).items():
        if isinstance(declared, words.Field):
            yield declared, getattr(item, name)
