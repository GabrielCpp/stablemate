"""Holds an answer of the service against what the book says of it, over the records the play has made."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.asking import layered, taken
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.outcomes import Made, Outcomes
from ostler.servicebook.values import Asked, Fit, Mismatch, View, fill, fit, read_text, seconds, short
from ostler.servicebook.wire import Said


class Failed(Exception):
    """A step whose answer is not the one the book gives."""

    def __init__(self, element: str, request: str, mismatch: Mismatch, source: str) -> None:
        super().__init__(str(mismatch))
        self.element, self.request, self.mismatch, self.source = element, request, mismatch, source
        self.view: View | None = None
        self.left_out: list[str] = []


class NeverShown(Failed):
    """A wait that ran out before the app showed what it waited for."""


@dataclass
class Account:
    actor: words.Actor
    proof: str | None
    record: Any = None
    person: str = ""
    told: dict[str, Any] = field(default_factory=dict)

    def known(self) -> dict[str, Any]:
        """What a person can type without being told: how they sign in, and what their account holds."""
        return {**self.told, **(self.record.known() if self.record is not None else {})}


@dataclass
class Expected:
    answer: words.Answer | None
    of: Any
    asked: Asked
    records: words.Records
    rule: type[words.Rule] | None = None
    gone: words.Dependency | None = None
    reads: list[tuple[Any, Asked]] = field(default_factory=list)


@dataclass
class Waiting:
    record: words.Record
    until: float
    within: str


class Judge:
    def __init__(self, library: Library, ask: Callable[..., View]) -> None:
        self.library, self.ask = library, ask
        self.outcomes = Outcomes(library)
        self.records = words.Records()
        self.cut: set[str] = set()
        self.waiting: list[Waiting] = []
        self.given: set[int] = set()
        self.proven: set[int] = set()
        self.broke: set[tuple[int, int]] = set()
        self.makers: dict[int, tuple[words.Record, Any]] = {}
        self.shown_to: set[tuple[int, int]] = set()

    def forget(self) -> None:
        """Drops every record, for a stack that starts again with no data. What the play saw come out stays counted."""
        self.records = words.Records()
        self.outcomes.state_values.clear()
        for held in (self.waiting, self.given, self.proven, self.broke, self.makers, self.shown_to):
            held.clear()

    def hold(self, of: Any, asked: Asked, said: Said, *, expect: str | None = None, strict: bool = False, overheard: bool = False) -> View:
        if layered(of):
            met = self.outcomes.hold(of, asked, said, expect=expect, strict=strict, overheard=overheard)
            for name, shape in met.lists.items():
                self._reconcile(shape, getattr(met.view, name), self._due(of, asked, shape), asked.actor)
            met.view.made = [self._keep(each) for each in met.made]
            for each in met.view.made:
                self.makers.setdefault(id(each), (each, asked.actor))
            return met.view
        captured = self._captured(of, asked, said)
        full = Asked(asked.actor, {**captured, **{k: v for k, v in asked.__dict__.items() if v is not None or k not in captured}}, asked.flags)
        expected = self.predict(of, full, words.Records(self.records.held))
        view = self._held(of, expected, said, captured)
        view.made = list(expected.records.touched)
        self.records = words.Records(expected.records.held)
        self.note(of, expected)
        self._learn(view)
        return view

    def _due(self, of: Any, asked: Asked, shape: words.Listed) -> words.Records:
        """The records a list is held to: every one, or when the book names its state, the ones a filter sent names."""
        if shape.state is None:
            return self.records
        sent = {name: value for name in taken(of) if (value := asked.__dict__.get(name)) is not None}
        return words.Records([each for each in self.records.held
                              if all(each.known().get(name) == value for name, value in sent.items())])

    def told(self, of: Any, asked: Asked) -> list[words.Record]:
        """What a message that was just sent makes, which a later read must show."""
        if layered(of):
            made = self.outcomes.told(of, asked)
            return [] if made is None else [self._keep(made)]
        expected = self.predict(of, asked, words.Records(self.records.held))
        self.note(of, expected)
        if expected.rule is None:
            self.records = words.Records(expected.records.held)
            self.expect(of, expected.records.touched)
        return list(expected.records.touched)

    def _keep(self, made: Made) -> words.Record:
        """Adds a record to the ones the play knows. One told of twice stays the first one."""
        kind, named = type(made.record), made.record.known()
        key = identity(kind)
        before = self.records.get(kind, **{name: named[name] for name in key}) if set(key) <= set(named) else None
        if made.gone:
            self.records = words.Records([each for each in self.records.held if each is not before])
            return before or made.record
        if before is not None:
            return before
        self.records = words.Records((*self.records.held, made.record))
        if made.heard is not None:
            self.expect(made.heard, [made.record])
        return made.record

    def predict(self, of: Any, asked: Asked, records: words.Records) -> Expected:
        """What the book says comes back, worked out from the records it knows."""
        for rule in of.does.rules if of.does else ():
            if rule().broken(records, asked):
                answer = next((each for each in of.answers if each.refuses is rule), None)
                return Expected(answer, of, asked, records, rule=rule)
        inner: Expected | None = None
        reads: list[tuple[Any, Asked]] = []
        for call in of.calls:
            target = self.library.named(call.dependency, call.operation)
            if call.dependency.book in self.cut:
                answer = next((each for key, each in call.refused.items() if key is words.Unreachable), None)
                return Expected(answer, of, asked, records, gone=None if answer else call.dependency)
            inner = self.predict(target, self._passed(call, target, asked), records)
            if inner.rule or inner.gone:
                named = {getattr(key, "__name__", key): each for key, each in call.refused.items()}
                key = inner.rule.__name__ if inner.rule else "Unreachable"
                if key in named:
                    return Expected(named[key], of, asked, records, rule=inner.rule)
                return inner
            records = inner.records
            reads.append((target, inner.asked))
        if of.does:
            records = of.does().change(records, asked)
        answer = next((each for each in of.answers if not each.refuses), None)
        if answer is None and inner is not None:
            return Expected(inner.answer, inner.of, inner.asked, records, reads=inner.reads)
        return Expected(answer, of, asked, records, reads=reads)

    def changes(self, of: Any, asked: Asked) -> bool:
        if layered(of):
            return self.outcomes.changes(of, asked)
        try:
            return bool(self.predict(of, asked, words.Records(self.records.held)).records.touched)
        except (AttributeError, TypeError):
            return True

    def shown(self, condition: Any, asked: Asked, answer: Any = None) -> bool:
        if isinstance(condition, words.Flag):
            keeper = condition.turned_by.dependency.book
            return keeper not in self.cut and asked.flags.get(condition.name, False)
        return bool(condition(answer))

    def _captured(self, of: Any, asked: Asked, said: Said) -> dict[str, str]:
        if not issubclass(of, words.Command):
            return {}
        for answer in of.answers:
            if isinstance(answer.shape, str) and answer.code == said.code and not answer.refuses:
                known = {name: value for name, value in asked.__dict__.items() if value is not None}
                found = read_text(fill(answer.shape, known), said.text)
                if found:
                    return found
        return {}

    def _passed(self, call: words.Call, target: Any, asked: Asked) -> Asked:
        sent: dict[str, Any] = {}
        for name in target.fields():
            given = call.sends.get(name, getattr(asked, name, None))
            sent[name] = given(asked) if callable(given) else given
        own = target.role is not None and target.role.signs_in is None
        return Asked(target.role if own else asked.actor, sent, asked.flags)

    def _held(self, of: Any, expected: Expected, said: Said, captured: Mapping[str, str]) -> View:
        answer, gave = expected.answer, f"answered {said.code} {short(said.text)}".rstrip()
        if said.open:
            gave = "kept running"
        if answer is None:
            what = expected.rule.__name__ if expected.rule else f"{expected.gone.book if expected.gone else 'it'} being unreachable"
            raise Mismatch(f"gives no answer for {what}", gave, kind="Missing")
        self._same_code(of, answer, said, gave)
        values = {**expected.asked.__dict__, **captured}
        if expected.rule and answer.shape is None:
            words_of = fill(expected.rule.message, values)
            if words_of not in said.text:
                raise Mismatch(f'says "{words_of}"', gave)
            return View(said.code, said.text)
        if isinstance(answer.shape, str):
            if read_text(fill(answer.shape, values), said.text) is None:
                raise Mismatch(f'says "{fill(answer.shape, values)}"', gave)
            return View(said.code, said.text, captured)
        if answer.shape is None:
            return View(said.code, said.text)
        if callable(answer.shape) and not isinstance(answer.shape, type):
            self._same_lines(expected, answer, said)
            return View(said.code, said.text)
        return self.read(expected, said)

    def _same_code(self, of: Any, answer: words.Answer, said: Said, gave: str) -> None:
        if answer.stays_open and issubclass(of, words.Command):
            if not said.open:
                raise Mismatch("keeps running until it is stopped", gave)
        elif said.code != answer.code:
            listed = {each.code for each in of.answers}
            known = not of.answers or said.code in listed or said.code is None
            raise Mismatch(f"answers {answer.code}", gave, kind="Wrong" if known else "Missing")

    def _same_lines(self, expected: Expected, answer: words.Answer, said: Said) -> None:
        own = expected.asked
        account = own.actor if isinstance(own.actor, Account) else None
        read = [self.ask(target, None, {
            name: value for name, value in inner.__dict__.items() if name in target.fields()
        }, account=account) for target, inner in expected.reads]
        shape: Any = answer.shape
        due, printed = list(shape(own, *read)), said.text.splitlines()
        if due != printed:
            raise Mismatch(f"prints {short(due)}", f"printed {short(printed)}")

    def read(self, expected: Expected, said: Said) -> View:
        """An answer in the book's own types, with every record it lists held against the ones the play made."""
        answer, asked = expected.answer, expected.asked
        assert answer is not None
        use = Fit(asked, lambda condition: self.shown(condition, asked), strict=not self.library.home(expected.of).vendor)
        told = fit(answer.shape, said.body, use, answer.when)
        if isinstance(told, words.Record):
            told = told.known()
        view = View(said.code, said.text, told if isinstance(told, dict) else {"entries": told})
        for (owner, name), value in use.learned.items():
            for record in expected.records.touched:
                if type(record) is owner and record in expected.records.held:
                    self._same(record, {name: value})
                    record.__dict__[name] = value
        shapes = answer.shape if isinstance(answer.shape, Mapping) else {"entries": answer.shape}
        for name, shape in shapes.items():
            if isinstance(shape, words.Listed) and isinstance(shape.of, type):
                self._reconcile(shape, getattr(view, fill(name, asked.__dict__)), expected.records)
        return view

    def _same(self, known: words.Record, told: Mapping[str, Any]) -> None:
        for name, value in told.items():
            if name in known.known() and known.known()[name] != value:
                raise Mismatch(f"{type(known).__name__} has {name} {short(known.known()[name])}", f"gave {short(value)}")

    def _reconcile(self, shape: words.Listed, listed: list[words.Record], records: words.Records, reader: Any = None) -> None:
        """Knows each record a list shows, and reports one it lacks. One another person made may be hidden from this reader."""
        key = identity(shape.of)
        shown = {tuple(getattr(each, name) for name in key): each for each in listed}
        full = shape.most is not None and len(listed) >= shape.most
        for known in records.all(shape.of):
            told = known.known()
            found = shown.get(tuple(told[name] for name in key)) if set(key) <= set(told) else next(
                (each for each in listed if each == known), None)
            if found is not None:
                self._same(known, found.known())
                known.__dict__.update(found.known())
                self.shown_to.add((id(known), id(reader)))
                for each in [each for each in self.waiting if each.record is known]:
                    self.waiting.remove(each)
            elif any(each.record is known for each in self.waiting) or shape.state is not None and self._others(known, reader):
                continue
            elif not (full and self._older(shape, known, listed)):
                raise Mismatch(f"lists {known}", f"listed {len(listed)} without it")

    def _others(self, record: words.Record, reader: Any) -> bool:
        """Whether another person made a record that this reader was never shown."""
        return self.makers.get(id(record), (record, None))[1] not in (None, reader) and (id(record), id(reader)) not in self.shown_to

    def _older(self, shape: words.Listed, known: words.Record, listed: list[words.Record]) -> bool:
        if not shape.order or shape.order not in known.known():
            return True
        mine, last = known.known()[shape.order], getattr(listed[-1], shape.order)
        return bool(mine <= last if shape.newest_first else mine >= last)

    def _learn(self, view: View) -> None:
        for record in view.made:
            reader = self.reader_of(type(record), missing_ok=True)
            if reader is not None and isinstance(reader, type) and not self.library.home(reader).vendor:
                heard = next((of for of in self.library.home(record.__class__).of(words.Heard) if of.does), None)
                if heard is not None and not set(type(record).fields()) <= set(record.known()):
                    self.expect(heard, [record])

    def expect(self, of: Any, touched: Any) -> None:
        for record in touched:
            if not any(each.record is record for each in self.waiting):
                self.waiting.append(Waiting(record, time.monotonic() + seconds(of.within), of.within))

    def reader_of(self, of: type[words.Record], *, missing_ok: bool = False) -> Any:
        name = of.read_by
        if name is not None:
            if isinstance(name, words.Ref):
                return self.library.find(name)
            return self.library.home(of).elements[str(name)]
        home = self.library.home(of)
        for op in self.outcomes.reader.interfaces(home):
            if not issubclass(op, words.Operation):
                continue
            written = {self.library.find(s.each) for s in self.outcomes.reader.writes(op) if s.each}
            if of in written:
                continue
            for row in self.outcomes.reader.cases(op).rows:
                head = row.out[0]
                if not isinstance(head, words.Answer):
                    continue
                if head.shape is of or (isinstance(head.shape, words.Listed) and head.shape.of is of):
                    return op
                if any(v is of or (isinstance(v, words.Listed) and v.of is of) for v in head.fields.values()):
                    return op
        if missing_ok:
            return None
        raise BookError(f"{of.__name__} has no non-mutating reader operation")

    def note(self, of: Any, expected: Expected) -> None:
        if expected.answer is not None:
            self.given.add(id(expected.answer))
        if expected.rule:
            self.proven.add(id(expected.rule))
            self.broke.add((id(of), id(expected.rule)))
        self.proven.add(id(of))


def identity(of: Any) -> tuple[str, ...]:
    first = of.unique[0] if of.unique else "id"
    named = (first,) if isinstance(first, str) else tuple(first)
    if not named or not set(named) <= set(of.fields()):
        raise BookError(f"{of.__name__} names no field that tells two of them apart: give it unique")
    return named
