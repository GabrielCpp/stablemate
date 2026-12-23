"""Sends the request each case of an operation describes, and counts a case only when the app gave its answer."""

from __future__ import annotations

import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from ostler.servicebook import asking, carrying, proving, words
from ostler.servicebook.cases import Key, Row, tested
from ostler.servicebook.conditions import field_violation_specs
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import NotSupplied
from ostler.servicebook.outcomes import REPLY
from ostler.servicebook.routes import Routes, identity
from ostler.servicebook.states import EMPTY, GIVEN, MISSING, Carries, Condition, FieldGroup, Group, Matches, OneOf, Setting, Text, Typed, Whole
from ostler.servicebook.values import sample


class CannotMake(Exception):
    """No request of a caller is the one a case describes."""


@dataclass
class Request:
    account: Account | None
    sends: dict[str, Any] = field(default_factory=dict)
    fixtures: list[proving.FixtureCall] = field(default_factory=list)
    arranged: dict[Key, str] = field(default_factory=dict)
    chosen: tuple[tuple[str, str], ...] = ()
    unmade: set[type[words.Record]] = field(default_factory=set)
    carried: set[type[words.Record]] = field(default_factory=set)


class CaseRequests:
    def __init__(self, probes: Any, op: type[words.Operation], routes: Routes) -> None:
        self.probes, self.op, self.player = probes, op, probes.player
        self.outcomes = self.player.judge.outcomes
        self.cases = self.outcomes.reader.cases(op)
        self.rows = [row for row, playable in tested(self.cases, routes.untested(op), probes.book.unseen) if playable]
        self.given = asking.given(op)

    def play(self) -> None:
        waiting, unmade = list[tuple[Row, Request]](), dict[str, int]()
        for row in self.rows:
            try:
                waiting.append((row, self._request(row)))
            except (CannotMake, NotSupplied) as reason:
                unmade[str(reason)] = unmade.get(str(reason), 0) + 1
        waiting = self._ask_each(waiting)
        if waiting and (makers := self._fill_states()):
            for _, request in waiting:
                self._prepare(request, makers)
            waiting = self._ask_each(waiting)
        if waiting:
            unmade["the app was never in the state they need"] = len(waiting)
        self.probes.report.notes += [
            f"{self.op.__name__}: {count} case{'' if count == 1 else 's'} not played: {why}" for why, count in unmade.items()]

    def _ask_each(self, waiting: list[tuple[Row, Request]]) -> list[tuple[Row, Request]]:
        """Sends each different request once, and gives back the cases whose answer never came."""
        left, asked = list[tuple[Row, Request]](), dict[Any, frozenset[str] | None]()
        for row, request in waiting:
            key = (id(request.account), request.chosen)
            if key not in asked:
                asked[key] = self._ask(row, request)
            gave = asked[key]
            if gave is None:
                continue
            if gave != {str(row.out[0].case_name), str(row.out[0].code)}:
                left.append((row, request))
                continue
            self.probes.report.played("boxes", f"{self.op.__name__}, {self._label(row)}")
        return left

    def _ask(self, row: Row, request: Request) -> frozenset[str] | None:
        try:
            made = {self._record(each): self.player.make(each) for each in request.fixtures
                    if self._record(each) not in request.unmade or self._record(each) in request.carried}
            sends = carrying.supplied(self.probes.library, request.sends, made)
            with self._arranged(request):
                answer = self.player.ask(self.op, None, self._ids_of(made) | sends, account=request.account)
        except Exception as error:
            self.probes.failed("boxes", self.op, self._label(row), error)
            return None
        return answer.met.get((self.op.__name__, REPLY), frozenset())

    def _record(self, call: proving.FixtureCall) -> type[words.Record]:
        return self.probes.library.find(self.probes.library.find(call.of).record)

    def _taken(self) -> dict[str, words.Field]:
        """What the operation takes that names one record, by the name it is sent under."""
        return {name: each for name, each in asking.fields(self.op).items() if identity(each)}

    def _ids_of(self, made: Mapping[type[words.Record], Any]) -> dict[str, Any]:
        """The ids of the prepared records, under the names the operation takes them by."""
        found = dict[str, Any]()
        for name, each in self._taken().items():
            record = made.get(self.probes.library.find(each.owner))
            value = record.get(each.name) if isinstance(record, Mapping) else getattr(record, each.name, None)
            if value is not None:
                found[name] = value
        return found

    def _prepare(self, request: Request, makers: Mapping[type[words.Record], proving.Fixture]) -> None:
        """Gives a request a record of its own for each one it takes, so no other case has used it up."""
        request.unmade.clear()
        ready = {self._record(each) for each in request.fixtures}
        for name, each in self._taken().items():
            record = self.probes.library.find(each.owner)
            if name not in request.sends and record in makers and record not in ready:
                request.fixtures.insert(0, makers[record]())
                ready.add(record)

    @contextmanager
    def _arranged(self, request: Request) -> Iterator[None]:
        self.outcomes.arranged = request.arranged
        try:
            yield
        finally:
            self.outcomes.arranged = {}

    def _fill_states(self) -> dict[type[words.Record], proving.Fixture]:
        """Makes one record of each state the cases tell apart, and gives the fixture that made each."""
        records = {id(state.each): state.each for group in self.cases.varied.values()
                   if (state := group.of) is not None and isinstance(state, type) and issubclass(state, words.State) and state.each}
        makers = dict[type[words.Record], proving.Fixture]()
        for record in map(self.probes.library.find, records.values()):
            for each in self.probes.library.home(record).having(proving.Fixture):
                if self.probes.library.find(each.record) is record:
                    makers.setdefault(record, each)
        for each in makers.values():
            try:
                self.player.make(each())
                self.player.arrive()
            except Exception as error:
                self.probes.failed("boxes", self.op, f"with {each.record.__name__} kept", error)
                return {}
        return makers

    def _request(self, row: Row) -> Request:
        request = Request(self._usual())
        people = list[tuple[Key, Condition, frozenset[str]]]()
        for (key, group), values in zip(self.cases.varied.items(), row.values, strict=True):
            if isinstance(group, Condition) and any(isinstance(group.bindings[each], words.Actor) for each in values):
                people.append((key, group, values))
            else:
                self._choose_any(request, key, group, values)
        if request.account is not None or self.op.role is None:
            self._sign_in(request, people)
        asked = self.player.asked(self.op, request.account, self.player.filled(self.op, request.sends, request.account))
        with self._arranged(request):
            meant = {each.values for each in self.outcomes.meant(self.op, asked)}
        varied = [[*self.outcomes.reader.groups(self.op)].index(key) for key in self.cases.varied]
        if not any(all(one[at] & mine for at, mine in zip(varied, row.values, strict=True)) for one in meant):
            raise CannotMake("no request brings them about")
        return request

    def _usual(self) -> Account | None:
        role = self.op.role[0] if isinstance(self.op.role, tuple) else self.op.role
        named = [each.of if isinstance(each, Setting) else each for each in self.given.values()]
        signs = role or next((each for each in named if isinstance(each, words.Actor)), None)
        return self.player.account(signs) if signs is not None else None

    def _sign_in(self, request: Request, people: list[tuple[Key, Condition, frozenset[str]]]) -> None:
        """Asks as the first person who meets every condition the case binds to people."""
        usual = [request.account.actor] if request.account else []
        named = [each for _, group, values in people for name, each in group.bindings.items() if name in values and isinstance(each, words.Actor)]
        actor = next((each for each in [*usual, *named] if all(self._met_by(each, group, values) for _, group, values in people)), None)
        if actor is None and people:
            raise CannotMake("nobody the book names meets it")
        if actor is not None and actor not in usual:
            request.account = self.player.account(actor)
            request.chosen += (("as", actor.role),)
        if self.op.role is None:
            request.arranged |= {key: next(each for each in values if group.bindings[each] is actor) for key, group, values in people}

    def _met_by(self, actor: words.Actor, group: Condition, values: frozenset[str]) -> bool:
        if self.op.role is None:
            return any(group.bindings[each] is actor for each in values)
        return asking.as_asker(self.op, group, actor) in values

    def _choose_any(self, request: Request, key: Key, group: Group, values: frozenset[str]) -> None:
        """Takes the first value of a case, in the book's order, that a caller can give."""
        reasons = list[CannotMake | NotSupplied]()
        for value in (each for each in group.names if each in values):
            try:
                return self._choose(request, key, group, value)
            except (CannotMake, NotSupplied) as reason:
                reasons.append(reason)
        raise reasons[0]

    def _choose(self, request: Request, key: Key, group: Group, value: str) -> None:
        name = next((name for name, each in self.given.items() if each is group or isinstance(group, FieldGroup) and each is group.field), None)
        first = value == group.names[0]
        state = group.of if isinstance(group.of, type) and issubclass(group.of, words.State) else None
        if first and state is not None and state.each is not None:
            request.unmade.add(self.probes.library.find(state.each))
        if isinstance(group, Condition):
            self._set_up(request, key, group, value)
        elif any(group is each for each in self.outcomes.proofs(self.op)):
            if value == MISSING:
                request.account = None
            elif not first:
                raise CannotMake(f'the play has no proof that is "{value}"')
        elif isinstance(group, FieldGroup) and not first:
            if name is None:
                raise CannotMake(f"the caller gives no {group.name}")
            kinds = dict(field_violation_specs(group.field))
            request.sends[name] = violating_value(group.field, kinds[value], value) if value in kinds else value
            request.arranged[key] = value
        elif name is not None and first and isinstance(group, FieldGroup):
            if group.field.required:
                return
            request.sends[name] = sample(name, group.field)
        elif name is not None and isinstance(group, Setting) and value == group.inner.names[0]:
            others = dict.fromkeys(asking.settings(self.op).keys() - {name})
            if self.player.filled(self.op, others, request.account)[name] is not None:
                return
            request.sends[name] = given_value(group, value) if group.default is None else group.default
        elif name is not None and not isinstance(group, FieldGroup) and not (first and asking.described(value)):
            request.sends[name] = given_value(group, value)
        else:
            return
        request.chosen += ((".".join(key), value),)

    def _set_up(self, request: Request, key: Key, group: Condition, value: str) -> None:
        proof = group.bindings[value]
        if isinstance(proof, proving.Fixture):
            request.fixtures.append(proof())
        elif isinstance(proof, proving.FixtureCall):
            request.fixtures.append(proof)
        elif isinstance(proof, Carries):
            request.sends.update(proof.sends)
            for record, maker in carrying.makers(self.probes.library, self.probes.book, proof).items():
                request.carried.add(record)
                if record not in map(self._record, request.fixtures):
                    request.fixtures.append(maker())
        elif value != group.names[0]:
            raise CannotMake(f'the book binds "{value}" to nothing a play can do')
        request.arranged[key] = value

    def _label(self, row: Row) -> str:
        return ", ".join(f"{key[1]}={next(name for name in group.names if name in each)}"
                         for (key, group), each in zip(self.cases.varied.items(), row.values, strict=True)) or "default"


def given_value(group: Group, value: str) -> Any:
    """What a caller sends to give a group one of its values. None leaves it out."""
    if isinstance(group, Typed) and value not in (MISSING, EMPTY):
        return given_value(group.inner, value)
    if value in (MISSING, EMPTY):
        return None if value == MISSING else ""
    if isinstance(group, Text):
        length = {"longest": group.longest, "too long": (group.longest or 0) + 1}.get(value)
        return sample(group.name or "text", asking.field_of(group)) if length is None else "a" * length
    if isinstance(group, Whole):
        return {GIVEN: group.least, "too low": group.least - 1, "too high": group.most + 1}.get(value, "words")
    if isinstance(group, Matches):
        if value == group.default:
            return None
        if value == "nowhere":
            return f"no-such-{secrets.token_hex(3)}"
    if isinstance(group, OneOf) and not asking.described(value):
        return value
    raise CannotMake(f'"{value}" tells a value of {group.name or "a group"} and gives none to send')


def violating_value(field: words.Field, kind: str, label: str) -> Any:
    if kind == "missing":
        return None
    if kind == "type":
        return "not-a-number"
    if kind == "one_of":
        return "__invalid_option__"
    if field.type is str:
        if label == "empty":
            return ""
        if field.least is not None and label.startswith("shorter"):
            return "a" * max(0, int(field.least) - 1)
        if field.most is not None:
            return "a" * (int(field.most) + 1)
        return ""
    if field.type in (int, float):
        if field.least is not None and label.startswith("below"):
            return field.least - 1
        if field.most is not None:
            return field.most + 1
    return None
