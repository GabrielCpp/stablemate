"""Holds what a service answered against the cases its book gives for that request."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ostler.servicebook import asking, words
from ostler.servicebook.case_parts import about_what_is_kept, kept, replies, unsent
from ostler.servicebook.cases import INTERFACES, Key, Row, reader_of, tested
from ostler.servicebook.lists import ANYTHING, counted, listed
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.refusals import refusals
from ostler.servicebook.states import MISSING, UNREACHABLE, Answer, Condition, From, GoesTo, Group, Matches, OneOf, Sends, Value, Writes, declared
from ostler.servicebook.values import BLANK, Asked, Fit, Mismatch, View, fit, of_type, short
from ostler.servicebook.wire import Said

PER_RECORD = re.compile(r"a line per [^:]+: (.+)")
NO_LINE = "no line"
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
        self.library, self.reader = library, reader_of(library)
        self.seen: dict[int, set[str]] = {}
        self.seen_rows: dict[int, set[tuple[tuple[frozenset[str], ...], str]]] = {}
        self.state_values: dict[int, str] = {}
        self.arranged: dict[Key, str] = {}
        self.foretold: dict[int, frozenset[str]] = {}

    def meant(self, of: Any, asked: Asked, met: Mapping[Key, frozenset[str]] | None = None, *,
              overheard: bool = False, unsettled: bool = False) -> list[Row]:
        """The cases a request may be: what it sends is known, a state may be any of its values, and nothing is lost unless a named case folds it.
        What the play arranged and an earlier answer settled stands, and a call a page made itself may meet any value of a condition.
        An unsettled request may be about any record, so what the last write left says nothing of the one it meets."""
        allowed, due = self.allowed(of, asked, met, overheard=overheard, unsettled=unsettled), self.foretold.get(id(of), set()) if overheard else set()
        spread = [(each, each | {*group.failures}) for each, group in zip(allowed.values(), self.reader.groups(of).values(), strict=True)]
        return [row for row in self.rows(of) if all(
            values & each[bool(due & replies(row.out[0]))] for each, values in zip(spread, row.values, strict=True))]

    def rows(self, of: Any) -> list[Row]:
        """Every case of an element, told apart by all its values."""
        return self.reader.rows(of, frozenset(self.reader.groups(of)))[0]

    def allowed(self, of: Any, asked: Asked, met: Mapping[Key, frozenset[str]] | None, *,
                 overheard: bool = False, unsettled: bool = False, chosen: bool = False) -> dict[Key, set[str]]:
        """The values each thing may have for this request. A choice the code makes for itself is the normal one unless `chosen`."""
        groups, fixed, known = self.reader.groups(of), self._sent(of, asked, overheard=overheard), {**(met or {}), **self._collapsed(of, asked, met)}
        return {
            key: {self.arranged[key]} if key in self.arranged
            else {*known[key]} if key in known and unsent(group, fixed)
            else {*group.names} - {*group.failures} if chosen and isinstance(group, OneOf) and unsent(group, fixed)
            else {*group.names} - {*group.failures} if overheard and isinstance(group, Condition) and unsent(group, fixed)
            else {*group.names} - {*group.failures} if unsettled and id(group) not in fixed and about_what_is_kept(group)
            else self._may_be(of, group, fixed.get(id(group)), asked) & known.get(key, {*group.names})
            for key, group in groups.items()}

    def leads(self, of: Any) -> list[Any]:
        """The screens some case of a screen sends a person to."""
        rows, _ = self.reader.rows(of, frozenset(self.reader.groups(of)))
        return [*dict.fromkeys(each.given[0] for row in rows for each in row.out if isinstance(each, GoesTo))]

    def hold(self, of: Any, asked: Asked, said: Said, *, expect: str | None = None, strict: bool = False, overheard: bool = False) -> Met:
        """Finds the case an answer is, or raises with the closest one."""
        rows = [(row, row.out[0]) for row in self._possible(of, asked, overheard=overheard, unsettled=expect is not None or not strict)
                if isinstance(row.out[0], Answer)]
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
        for row, answer in sorted(rows, key=lambda each: each[1].shape != said.text.strip()):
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
            view.met = {**view.met, (of.__name__, REPLY): replies(answer)}
            view.cells = dict(answer.fields)
            return Met(view, self._whole_lists(of, asked, answer), list(self._made(of, row, answer, asked, view)))
        if not missed:
            raise BookError(f"{of.__name__}.result gives no answer for what the play sent")
        raise next((each for near, each in missed if near), missed[0][1])

    def _possible(self, of: Any, asked: Asked, *, overheard: bool, unsettled: bool) -> list[Row]:
        """The cases a request may be. One that breaks a limit of a field never goes through."""
        rows = self.meant(of, asked, overheard=overheard, unsettled=unsettled)
        refused = refusals(self.reader, of, asked.__dict__)
        if not refused or not rows:
            return rows
        usual = self.reader.rows(of, frozenset())[0][0].out[0]
        return [*(replace(rows[0], out=(each,)) for each in refused), *(row for row in rows if str(row.out[0]) != str(usual))]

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
        A call nothing answered is lost, and one the play never heard may have got any reply its own book gives the same caller."""
        found = dict[Key, frozenset[str]]()
        for below in self.reader.chain(of):
            for name, each in declared(below).items():
                if not isinstance(each, From) or each.state:
                    continue
                target = self.library.find(each.element)
                if not each.collapse:
                    if (met or {}).get((target.__name__, REPLY)) == {UNREACHABLE}:
                        found[below.__name__, name] = frozenset({UNREACHABLE})
                    continue
                reply = self._replies(target, asked) if met is None else met.get((target.__name__, REPLY))
                if reply is not None:
                    found[below.__name__, name] = frozenset(
                        bucket for bucket, replies in each.collapse.items() if reply & {str(item) for item in replies})
        return found

    def _replies(self, of: Any, asked: Asked) -> frozenset[str] | None:
        """Every reply an operation of the repository may give another service that calls it for this person."""
        if self.library.home(of).vendor or not asking.layered(of):
            return None
        signed = {id(each): {each.names[0]} for each in self.proofs(of) if getattr(asked.actor, "proof", None)}
        groups = self.reader.groups(of)
        allowed = {key: signed.get(id(group)) or (
            self._may_be(of, group, None, asked) if kept(group) or isinstance(group, Condition) else {*group.names} - {*group.failures})
                   for key, group in groups.items()}
        rows, _ = self.reader.rows(of, frozenset(groups))
        return frozenset().union(*(
            replies(row.out[0]) for row in rows if all(values & allowed[key] for key, values in zip(groups, row.values, strict=True))))

    def proofs(self, of: Any) -> list[Group]:
        """What an element and the layers below it tell apart in the proof of who is asking."""
        found = [asking.beside(below).get(asking.proof_key(below)) for below in self.reader.chain(of) if isinstance(below, type)]
        return [each for each in found if isinstance(each, Group)]

    def _may_be(self, of: Any, group: Group, sent: set[str] | None, asked: Asked) -> set[str]:
        if sent is not None:
            return sent
        state = group.of if isinstance(group.of, type) and issubclass(group.of, words.State) else None
        if state is None:
            return {asking.as_asker(of, group, asked.actor) if isinstance(group, Condition) else group.names[0]}
        if isinstance(state.copy_of, words.Flag) and {"on", "off"} <= {*group.names}:
            return {"on" if asked.flags.get(state.copy_of.name) else "off"}
        if id(state) in self.state_values and self.state_values[id(state)] in group.names:
            return {self.state_values[id(state)]}
        return {*group.names} - {*group.failures}

    def _sent(self, of: Any, asked: Asked, *, overheard: bool = False) -> dict[int, set[str]]:
        """The value of each thing the caller gives, by its group. What a page sent that no example spells stays open."""
        sent = asked.__dict__
        found = {id(each): each.meets(sent.get(name)) for name, each in asking.given(of).items() if isinstance(each, Group)
                 and not asking.carries(each) and not (overheard and isinstance(each, Condition) and sent.get(name, MISSING) not in each.names)}
        for group in self.reader.groups(of).values():
            if isinstance(group, Condition) and (made := group.carried(sent)):
                found[id(group)] = {made}
        return found | {id(each): {each.names[0]} if getattr(asked.actor, "proof", None) else {MISSING} & {*each.names} for each in self.proofs(of)}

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
            if value is None:
                if got is not None:
                    raise Mismatch(f"answers with no {name}", f"answered {name}: {got}")
                continue
            if got is None or isinstance(value, str) and self._line(value, asked).fullmatch(got) is None:
                raise Mismatch(f"answers {name}: {value}", f"answered {name}: {got}" if got is not None else f"sent no {name}")
        if isinstance(answer.shape, str):
            return View(said.code, said.text, self._read(answer, asked, said.text))
        if isinstance(answer.shape, words.Field) and answer.shape.type is bytes:
            raw = said.raw if said.raw or not said.text else said.text.encode()
            return View(said.code, said.text, {"body": of_type(answer.shape, raw)})
        if answer.shape is not None:
            whole, use = answer.shape, self._use(of, asked)
            if answer.fields and isinstance(whole, type) and issubclass(whole, words.Record):
                whole = {**whole.fields(), **self._shape(of, answer, asked, said.body).body}
            told = fit(whole, said.body, use, {})
            values = told if isinstance(told, dict) else {"items": told} if isinstance(told, list) else told.known()
            return View(said.code, said.text, values, use.learned)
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
            counted(value, len(told[name]))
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
                counted(value, len(lines))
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
        if isinstance(answer.shape, type) and self.library.find(answer.shape) is self.library.find(kind):
            return {name: view.__dict__[name] for name in kind.fields() if name in view.__dict__}
        if isinstance(answer.shape, Mapping):
            return {name: value for (owner, name), value in view.learned.items() if owner is kind}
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
