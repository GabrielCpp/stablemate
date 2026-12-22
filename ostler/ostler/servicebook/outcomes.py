"""Holds what a service answered against the cases its book gives for that request."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ostler.servicebook import asking, words
from ostler.servicebook.cases import INTERFACES, Key, Reader, Row, tested
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.states import MISSING, Answer, Condition, From, GoesTo, Group, Matches, Newest, Sends, Shows, Value, Writes, declared
from ostler.servicebook.values import Asked, Fit, Mismatch, View, fit, of_type, short
from ostler.servicebook.wire import Said

BLANK = re.compile(r"<([^<>]+)>")
PER_RECORD = re.compile(r"a line per [^:]+: (.+)")
NO_LINE = "no line"
ANYTHING = words.Field(object)
REPLY = ""


@dataclass
class Met:
    """The case an answer turned out to be, and what it brought about."""

    view: View
    lists: dict[str, words.Listed]
    made: list[Made]


@dataclass
class Made:
    record: words.Record
    heard: Any = None
    gone: bool = False


@dataclass
class Shape:
    """The body an answer gives, with what stays out of it and how many entries each list holds."""

    body: dict[str, Any] = field(default_factory=dict)
    when: dict[str, bool] = field(default_factory=dict)
    lists: dict[str, Any] = field(default_factory=dict)


class Outcomes:
    def __init__(self, library: Library) -> None:
        self.library, self.reader = library, Reader(library)
        self.seen: dict[int, set[str]] = {}
        self.seen_rows: dict[int, set[tuple[tuple[frozenset[str], ...], str]]] = {}
        self.state_values: dict[int, str] = {}

    def meant(self, of: Any, asked: Asked, met: Mapping[Key, frozenset[str]] | None = None, *, overheard: bool = False) -> list[Row]:
        """The cases a request may be: what it sends is known, a state may be any of its values, and nothing is lost.
        What an earlier answer settled stands, and a call a page made itself may meet any value of a condition."""
        groups, fixed, known = self.reader.groups(of), self._sent(of, asked), {**(met or {}), **self._collapsed(of, asked, met)}
        allowed = {
            key: {*known[key]} if key in known and _unsent(group, fixed)
            else {*group.names} - {*group.failures} if overheard and isinstance(group, Condition) and _unsent(group, fixed)
            else self._may_be(of, group, fixed.get(id(group)), asked) & known.get(key, {*group.names})
            for key, group in groups.items()}
        rows, _ = self.reader.rows(of, frozenset(groups))
        return [row for row in rows if all(values & allowed[key] for key, values in zip(groups, row.values, strict=True))]

    def leads(self, of: Any) -> list[Any]:
        """The screens some case of a screen sends a person to."""
        rows, _ = self.reader.rows(of, frozenset(self.reader.groups(of)))
        return [*dict.fromkeys(each.given[0] for row in rows for each in row.out if isinstance(each, GoesTo))]

    def hold(self, of: Any, asked: Asked, said: Said, *, expect: str | None = None, strict: bool = False, overheard: bool = False) -> Met:
        """Finds the case an answer is, or raises with the closest one."""
        rows = [(row, row.out[0]) for row in self.meant(of, asked, overheard=overheard) if isinstance(row.out[0], Answer)]
        if expect is not None:
            rows = [
                (row, ans) for row, ans in rows
                if expect in (ans.case_name, ans.code, str(ans.code))
            ]
            if not rows:
                raise Mismatch(f"answers {expect}", f"no book outcome matches expect={expect!r}")
        elif strict and len({str(ans) for _, ans in rows}) > 1:
            options = ", ".join(dict.fromkeys(str(ans) for _, ans in rows))
            raise Mismatch(
                f"predicted one outcome (pass expect=... to choose among: {options})",
                f"answered {said.code} {short(said.text)}".rstrip(),
            )
        missed = list[tuple[bool, Mismatch]]()
        for row, answer in rows:
            try:
                view = self._fits(of, answer, asked, said)
            except Mismatch as mismatch:
                missed.append((answer.code == said.code, mismatch))
                continue
            self.see(of, row)
            for effect in row.out[1:]:
                if isinstance(effect, Writes):
                    self.state_values[id(self.library.find(effect.state))] = effect.now
            same = [each.values for each, other in rows if str(other) == str(answer)]
            view.met = {key: frozenset().union(*(values[at] for values in same)) for at, key in enumerate(self.reader.groups(of))}
            view.met = {**view.met, (of.__name__, REPLY): frozenset({str(answer.case_name), str(answer.code)})}
            view.cells = dict(answer.fields)
            return Met(view, self._whole_lists(of, asked, answer), list(self._made(of, row, answer, asked, view)))
        if not missed:
            raise BookError(f"{of.__name__}.result gives no answer for what the play sent")
        raise next((each for near, each in missed if near), missed[0][1])

    def asks(self, of: Any) -> list[Any]:
        """The endpoints an element calls itself, and none that those call in turn."""
        found = list[Any]()
        for each in declared(of).values():
            if isinstance(each, From) and not each.state:
                below = self.library.find(each.element)
                found += [below] if issubclass(below, INTERFACES) else self.asks(below)
        return [each for each in found if issubclass(each, words.Endpoint)]

    def unseen(self, of: Any, untested: Mapping[Key, set[str]]) -> tuple[int, list[str]]:
        """How many outcomes of a surface are to test, and the ones nothing in the play showed."""
        due = dict.fromkeys(str(row.out[0]) for row, kept in tested(self.reader.cases(of), untested) if kept)
        return len(due), [each for each in due if each not in self.seen.get(id(of), set())]

    def changes(self, of: Any, asked: Asked) -> bool:
        return any(isinstance(each, Sends) or isinstance(each, Writes) and each.state.each
                   for row in self.meant(of, asked)[:1] for each in row.out)

    def see(self, of: Any, row: Row) -> None:
        self.seen.setdefault(id(of), set()).add(str(row.out[0]))
        self.seen_rows.setdefault(id(of), set()).add((row.values, row.outcome))

    def stays_open(self, of: Any) -> bool:
        rows = self.reader.rows(of, frozenset(self.reader.groups(of)))[0]
        return any(isinstance(row.out[0], Answer) and row.out[0].stays_open for row in rows)

    def proof(self, of: Any) -> str:
        """The field of a sign-in's answer that proves who the caller is."""
        for row in self.reader.rows(of, frozenset(self.reader.groups(of)))[0]:
            fields = row.out[0].fields if isinstance(row.out[0], Answer) else {}
            if found := next((name for name, each in fields.items() if isinstance(each, words.Opaque)), None):
                return found
        raise BookError(f"{of.__name__} answers no Opaque field: a sign-in gives a proof")

    def told(self, of: Any, asked: Asked) -> Made | None:
        """The record a message leaves once it is heard, or None when the book keeps none of it."""
        kind = asking.told_of(of)
        if kind is None:
            return None
        sent = {name: value for name, value in asked.__dict__.items() if name in kind.fields() and value is not None}
        rows = self.meant(of, asked)
        for row in rows[:1]:
            self.see(of, row)
        kept = any(self._leaves(each, kind) for row in rows for each in row.out)
        return Made(kind(**sent), of) if kept else None

    def _collapsed(self, of: Any, asked: Asked, met: Mapping[Key, frozenset[str]] | None) -> dict[Key, frozenset[str]]:
        """The names an element gives the replies its calls got, where it folds a call's replies under names of its own.
        A call the play never heard may have got any reply its own book gives the same caller."""
        found = dict[Key, frozenset[str]]()
        for below in self.reader.chain(of):
            for name, each in declared(below).items():
                if not isinstance(each, From) or not each.collapse:
                    continue
                target = self.library.find(each.element)
                reply = self._replies(target, asked) if met is None else met.get((target.__name__, REPLY))
                if reply is not None:
                    found[below.__name__, name] = frozenset(
                        bucket for bucket, replies in each.collapse.items() if reply & {str(item) for item in replies})
        return found

    def _replies(self, of: Any, asked: Asked) -> frozenset[str] | None:
        """Every reply an operation of the repository may give another service that calls it for this person."""
        if self.library.home(of).vendor or not asking.layered(of):
            return None
        signed = {id(each): {each.names[0]} for each in self._proofs(of) if getattr(asked.actor, "proof", None)}
        groups = self.reader.groups(of)
        allowed = {key: signed.get(id(group)) or (
            self._may_be(of, group, None, asked) if _kept(group) or isinstance(group, Condition) else {*group.names} - {*group.failures})
                   for key, group in groups.items()}
        rows, _ = self.reader.rows(of, frozenset(groups))
        met = [row.out[0] for row in rows if all(values & allowed[key] for key, values in zip(groups, row.values, strict=True))]
        return frozenset(name for each in met if isinstance(each, Answer) for name in (str(each.case_name), str(each.code)))

    def _proofs(self, of: Any) -> list[Group]:
        """What an element and the layers below it tell apart in the proof of who is asking."""
        found = [asking.beside(below).get(asking.proof_key(below)) for below in self.reader.chain(of) if isinstance(below, type)]
        return [each for each in found if isinstance(each, Group)]

    def _may_be(self, of: Any, group: Group, sent: set[str] | None, asked: Asked) -> set[str]:
        if sent is not None:
            return sent
        state = group.of if isinstance(group.of, type) and issubclass(group.of, words.State) else None
        if state is None:
            return {_as_asker(of, group, asked.actor) if isinstance(group, Condition) else group.names[0]}
        if isinstance(state.copy_of, words.Flag) and {"on", "off"} <= {*group.names}:
            return {"on" if asked.flags.get(state.copy_of.name) else "off"}
        if id(state) in self.state_values and self.state_values[id(state)] in group.names:
            return {self.state_values[id(state)]}
        return {*group.names} - {*group.failures}

    def _sent(self, of: Any, asked: Asked) -> dict[int, set[str]]:
        """The value of each thing the caller gives, by its group."""
        found = {id(each): each.meets(asked.__dict__.get(name)) for name, each in asking.given(of).items()
                 if isinstance(each, Group) and not asking.carries(each)}
        for group in self.reader.groups(of).values():
            if isinstance(group, Condition) and (made := group.carried(asked.__dict__)):
                found[id(group)] = {made}
        signed = getattr(asked.actor, "proof", None)
        return found | {id(each): {each.names[0]} if signed else {MISSING} & {*each.names} for each in self._proofs(of)}

    def _fits(self, of: Any, answer: Answer, asked: Asked, said: Said) -> View:
        gave = "kept running" if said.open else f"answered {said.code} {short(said.text)}".rstrip()
        if answer.stays_open != said.open:
            raise Mismatch("keeps running until it is stopped" if answer.stays_open else f"answers {answer.code}", gave)
        if said.open:
            return View(said.code, said.text)
        if said.code != answer.code:
            known = {row.out[0].code for row in self.reader.rows(of, frozenset(self.reader.groups(of)))[0] if isinstance(row.out[0], Answer)}
            raise Mismatch(f"answers {answer.code}", gave, kind="Wrong" if said.code in known or said.code is None else "Missing")
        for name, value in answer.beside.items():
            got = said.beside.get(name)
            if got is None or isinstance(value, str) and self._line(value, asked).fullmatch(got) is None:
                raise Mismatch(f"answers {name}: {value}", f"answered {name}: {got}" if got is not None else f"sent no {name}")
        if isinstance(answer.shape, str):
            return View(said.code, said.text, self._read(answer, asked, said.text))
        if isinstance(answer.shape, words.Field) and answer.shape.type is bytes:
            raw = said.raw if said.raw or not said.text else said.text.encode()
            return View(said.code, said.text, {"body": of_type(answer.shape, raw)})
        if answer.shape is not None:
            told = fit(answer.shape, said.body, self._use(of, asked), {})
            values = told if isinstance(told, dict) else {"items": told} if isinstance(told, list) else told.known()
            return View(said.code, said.text, values)
        if not answer.fields:
            return View(said.code, said.text)
        streamed = getattr(of, "streaming", None) in ("server", "both")
        replies = (said.body if isinstance(said.body, list) else [said.body]) if streamed else [said.body]
        if not replies:
            return View(said.code, said.text)
        for reply in replies[:-1]:
            earlier = self._shape(of, answer, asked, reply)
            fit(earlier.body, reply, self._use(of, asked), earlier.when)
        shape = self._shape(of, answer, asked, replies[-1])
        told = fit(shape.body, replies[-1], self._use(of, asked), shape.when)
        for name, value in shape.lists.items():
            self._counted(value, len(told[name]))
        flags = {name: value for name, value in answer.fields.items() if isinstance(value, bool)}
        return View(said.code, said.text, {**flags, **told})

    def _read(self, answer: Answer, asked: Asked, text: str) -> dict[str, Any]:
        """What a text tells at the places its book leaves blank, a line for each record when the book says so."""
        said = str(answer.shape)
        each_line = PER_RECORD.fullmatch(said)
        if each_line is None and said != NO_LINE:
            found = self._line(said, asked).search(text)
            if found is None:
                raise Mismatch(f'says "{said}"', f"said {short(text) or 'nothing'}")
            return {name: of_type(value, found[name]) for name, value in answer.fields.items()
                    if isinstance(value, words.Field) and name in found.groupdict()}
        lines = [line for line in text.splitlines() if line.strip()]
        if each_line is None or not lines:
            if bool(lines) == (each_line is not None):
                return {}
            raise Mismatch(f"prints {answer.shape}", f"printed {short(text) or 'nothing'}")
        form = self._line(each_line[1], asked)
        wrong = next((line for line in lines if form.fullmatch(line) is None), None)
        if wrong is not None:
            raise Mismatch(f"prints {answer.shape}", f"printed {short(wrong)}")
        for value in answer.fields.values():
            if isinstance(value, Value):
                self._counted(value, len(lines))
        return {}

    def _line(self, template: str, asked: Asked) -> re.Pattern[str]:
        pieces, made, named = BLANK.split(template), "", set[str]()
        for at, piece in enumerate(pieces):
            sent = asked.__dict__.get(piece)
            if at % 2 == 0:
                made += re.escape(piece)
            elif isinstance(sent, str):
                made += re.escape(sent)
            elif piece.isidentifier() and piece not in named:
                named.add(piece)
                made += f"(?P<{piece}>.+?)"
            else:
                made += ".+?"
        return re.compile(rf"^{made}\s*$", re.MULTILINE)

    def _shape(self, of: Any, answer: Answer, asked: Asked, body: Any) -> Shape:
        """The body its fields describe. A yes or no with the name of a field of the records listed says whether they carry it."""
        shape, sent = Shape(), {id(each): name for name, each in asking.taken(of).items()}
        for name, value in answer.fields.items():
            if (whole := listed(value)) is not None:
                shape.lists[name], shape.body[name] = value, whole
            elif isinstance(value, Value):
                given = asked.__dict__.get(sent.get(id(value.group), ""))
                shape.body[name] = ANYTHING if given is None else given
            elif isinstance(value, str) and BLANK.search(value):
                shape.body[name] = ANYTHING
            elif not isinstance(value, bool):
                shape.body[name] = value
        for name, value in answer.fields.items():
            if not isinstance(value, bool):
                continue
            carried = [each for each in shape.lists if self._field(shape.body[each], name)]
            if carried:
                shape.when |= {f"{each}.{name}": value for each in carried}
            elif value or isinstance(body, dict) and name in body:
                shape.body[name] = value
        return shape

    def _field(self, whole: words.Listed, name: str) -> bool:
        each = whole.of
        return isinstance(each, type) and name in each.fields() and each.fields()[name].type is not bool

    def _use(self, of: Any, asked: Asked) -> Fit:
        return Fit(asked, bool, strict=not self.library.home(of).vendor)

    def _counted(self, value: Any, count: int) -> None:
        if not isinstance(value, Value) or not isinstance(value.group, Newest):
            return
        most = value.group.most
        due = {"some": 1 <= count < most, "none": count == 0}.get(value.name, count == most)
        if not due:
            wanted = {"some": f"1 to {most - 1}", "none": "nothing"}.get(value.name, f"the {most} newest")
            raise Mismatch(f"lists {wanted}", f"listed {count}")

    def _whole_lists(self, of: Any, asked: Asked, answer: Answer) -> dict[str, words.Listed]:
        """The lists of an answer that no filter cut, so every record the play knows belongs in them."""
        sent = {name for name in asking.taken(of) if asked.__dict__.get(name) is not None}
        filtered = any(isinstance(each, Matches) and name in sent for name, each in asking.taken(of).items())
        if filtered or isinstance(answer.shape, str):
            return {}
        found = {name: whole for name, value in answer.fields.items()
                 if (whole := listed(value)) is not None and isinstance(whole.of, type)}
        return {name: whole for name, whole in found.items() if whole.state is None or sent <= whole.of.fields().keys()}

    def _made(self, of: Any, row: Row, answer: Answer, asked: Asked, view: View) -> Iterator[Made]:
        sent = {id(each): asked.__dict__.get(name) for name, each in asking.taken(of).items()}
        owned = {each.of.name: asked.__dict__.get(name) for name, each in asking.taken(of).items()
                 if isinstance(each, Group) and isinstance(each.of, words.Field)}
        for out in row.out[1:]:
            if isinstance(out, Sends):
                heard = self.library.find(out.given[0])
                kind = asking.told_of(heard) if asking.layered(heard) and issubclass(heard, words.Operation) else None
                told = {name: value for name, each in out.fields.items() if (value := known(each, sent)) is not None}
                if kind is not None and self.told(heard, Asked(None, told)) is not None:
                    yield Made(kind(**{**told, **self._answered(kind, answer, view)}), heard)
            elif isinstance(out, Writes) and out.state.each:
                kind = out.state.each
                told = {**{name: value for name, value in {**asked.__dict__, **owned}.items() if name in kind.fields() and value is not None},
                        **self._answered(kind, answer, view)}
                yield Made(kind(**told), gone=not self._leaves(out, kind))

    def _leaves(self, out: Any, kind: Any) -> bool:
        return isinstance(out, Writes) and kind is not None and out.state.each is kind and out.now != out.state.permitted[0]

    def _answered(self, kind: type[words.Record], answer: Answer, view: View) -> dict[str, Any]:
        return {value.name: view.__dict__[name] for name, value in answer.fields.items()
                if isinstance(value, words.Field) and value.owner is kind and name in view.__dict__}


def known(value: Any, sent: Mapping[int, Any]) -> Any:
    """What a field of an outcome holds once the request is made, or None when only the service knows."""
    if isinstance(value, Value):
        return sent.get(id(value.group))
    if isinstance(value, dict):
        told = {name: known(each, sent) for name, each in value.items()}
        return None if None in told.values() else told
    return None if isinstance(value, (words.Field, type)) or isinstance(value, str) and BLANK.search(value) else value


def listed(value: Any) -> words.Listed | None:
    """The list a state's records make, in the order of the one time each of them carries when none is said."""
    if isinstance(value, words.Listed) and value.state is not None:
        each, most, newest, order, state = value.of, value.most, value.newest_first, value.order, value.state
    elif isinstance(value, Value) and isinstance(value.group, Newest):
        each, most, newest, order, state = value.group.of.each, getattr(value.group, "most", None), True, None, None
    else:
        return None
    times = [name for name, one in each.fields().items() if one.type is datetime] if each and newest else []
    return words.Listed(each or ANYTHING, state, order=order or (times[0] if len(times) == 1 else None), newest_first=newest, most=most,
                        least=getattr(value, "least", None))


def _unsent(group: Group, fixed: Mapping[int, set[str]]) -> bool:
    """Whether a value is neither the caller's to give nor a state the play keeps."""
    return id(group) not in fixed and not _kept(group)


def _kept(group: Group) -> bool:
    return isinstance(group.of, type) and issubclass(group.of, words.State)


def _as_asker(of: Any, group: Condition, account: Any) -> str:
    """The value a condition has for whoever asks. Whoever the element admits meets the usual one. Somebody barred meets the
    one that names them, or else the one that names somebody barred who signs in the same way."""
    asker, role = getattr(account, "actor", account), getattr(of, "role", None)
    admitted = role if isinstance(role, tuple) else (role,)
    bound = {name: each for name, each in group.bindings.items() if isinstance(each, words.Actor)}
    if asker is None or role is None or asker in admitted:
        return group.names[0]
    own = next((name for name, each in bound.items() if each is asker), None)
    if own is not None or not any(each in admitted for each in bound.values()):
        return own or group.names[0]
    return next((name for name, each in bound.items() if each not in admitted and each.signs_in is asker.signs_in), group.names[0])


def parts_of(shown: Shows, of: type[words.Screen | words.Frame]) -> list[words.Part]:
    """The parts a case shows, each with the parts inside it, and the ones it shows of the screen beneath."""
    given = [each for each in shown.given if isinstance(each, words.Part)]
    inside = {each.name for each in given}
    own = list(of.parts().values())
    return [*(each for each in own if each in given or each.inside in given or each.inside in inside),
            *(each for each in given if each not in own)]


def acts(of: type[words.Interaction]) -> tuple[words.Part | Press | Paste, ...]:
    """The parts and the keys an interaction acts with, in the order it acts."""
    return of.touches if isinstance(of.touches, tuple) else (of.touches,)


def touched(of: type[words.Interaction]) -> tuple[words.Part, ...]:
    reached = (each.part if isinstance(each, Paste) else each for each in acts(of))
    return tuple(each for each in reached if isinstance(each, words.Part))
