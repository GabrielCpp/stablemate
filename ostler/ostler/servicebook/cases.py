"""Lists the cases of a book: every combination its elements declare, and what comes out of each."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from copy import copy
from dataclasses import dataclass, replace
from itertools import product
from math import prod
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.case_parts import (
    ActorValue,
    Came,
    Row,
    TrackedValue,
    actor_group,
    collect_effects,
    implicit_sends,
    invoke_result,
    match_subjects,
    merged,
    misplaced,
    record_state_group,
    uses_self,
)
from ostler.servicebook.conditions import broken_limit, validators_of
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.states import ANSWERED, From, Gives, Group, Impossible, Outcome, Value, Writes, declared, said
from ostler.servicebook.trust import (
    APART,
    Key,
    ValidationRow,
    address_of,
    cell,
    listing,
    names_of,
    row_bucket_key,
    tested,
)

INTERFACES = (words.Operation, words.Screen, words.Interaction, words.Frame)


@dataclass(frozen=True)
class Cases:
    element: Any
    varied: dict[Key, Group]
    held: dict[Key, Group]
    total: int
    rows: list[Row]
    validation_rows: tuple[ValidationRow, ...] = ()


class Reader:
    """Calls the results of a library's books, the layer below first."""

    def __init__(self, library: Library) -> None:
        self.library = library
        self.known: dict[tuple[int, frozenset[Key]], tuple[list[Row], int]] = {}
        self.given: dict[int, set[Any]] = {}
        self.read_params: dict[int, set[str]] = {}
        self._matched_params: dict[int, set[str]] = {}
        self._effective: dict[int, dict[str, Group | From]] = {}
        self._groups: dict[int, dict[Key, Group]] = {}
        self._uses_self: dict[int, bool] = {}
        self._record_state: dict[int, tuple[Key, Group] | None] = {}
        self._unseen_by_found: dict[int, list[words.Unseen]] = {}

    def _match_subjects(self, found: Any) -> set[str]:
        if id(found) not in self._matched_params:
            self._matched_params[id(found)] = match_subjects(found)
        return self._matched_params[id(found)]

    def _uses_self_of(self, found: Any) -> bool:
        key = id(found)
        if key not in self._uses_self:
            self._uses_self[key] = uses_self(found)
        return self._uses_self[key]

    def _record_state_of(self, found: Any) -> tuple[Key, Group] | None:
        key = id(found)
        if key not in self._record_state:
            self._record_state[key] = record_state_group(found)
        return self._record_state[key]

    def _unseen_for(self, found: Any) -> list[words.Unseen]:
        key = id(found)
        if key not in self._unseen_by_found:
            self._unseen_by_found[key] = next((b.unseen for b in self.library.books.values() if key in b.homes), [])
        return self._unseen_by_found[key]

    def interfaces(self, book: Book) -> list[Any]:
        return [
            each for each in book.elements.values()
            if isinstance(each, type) and issubclass(each, INTERFACES) and getattr(each, "result", None) is not None
        ]

    def chain(self, element: Any) -> Iterator[Any]:
        """The element, and everything below it whose outcome or state it takes (stopping at collapsed cross-book calls)."""
        found = self.library.find(element)
        yield found
        for each in declared(found).values():
            if isinstance(each, From) and not each.collapse:
                yield from self.chain(each.element)
        if (sends := implicit_sends(found)) is not None:
            yield from self.chain(sends.element)

    def effective_declared(self, found: Any) -> dict[str, Group | From]:
        key = id(found)
        if key not in self._effective:
            items = dict(declared(found))
            if (actor := actor_group(found)) is not None:
                items = {"actor": actor, **items}
            if (sends := implicit_sends(found)) is not None:
                items["sends"] = sends
            self._effective[key] = items
        return self._effective[key]

    def groups(self, element: Any) -> dict[Key, Group]:
        """All that can vary in the outcome of an element, through every outcome it takes."""
        found = self.library.find(element)
        key = id(found)
        if key in self._groups:
            return self._groups[key]
        if self.outside(found):
            self._groups[key] = {}
            return self._groups[key]
        if getattr(found, "result", None) is None:
            raise BookError(f"{found.__name__} gives an outcome to another element and has no result")
        groups: dict[Key, Group] = {}
        for name, each in self.effective_declared(found).items():
            if isinstance(each, Group):
                groups[found.__name__, name] = each
            elif each.collapse:
                groups[found.__name__, name] = each.lost
                continue
            elif each.state or len(each.lost.names) > 1:
                groups[found.__name__, name] = each.lost
            if isinstance(each, From) and not each.state and not each.collapse:
                groups |= self.groups(each.element)
        if (extra := self._record_state_of(found)) is not None:
            ekey, group = extra
            if not any(ekey == existing or (existing[1] == "state" and group.of in g.links) for existing, g in groups.items()):
                groups[ekey] = group
        self._groups[key] = groups
        return groups

    def outside(self, found: Any) -> bool:
        """Whether an element only answers or fails: a place, or a vendor's operation whose book gives no result."""
        if getattr(found, "result", None) is not None:
            return False
        return issubclass(found, words.Resource) or self.library.home(found).vendor

    def names(self, element: Any) -> set[Any]:
        """Every name or answer code an element gives, over all its combinations and Validate refusals."""
        found = self.library.find(element)
        if id(found) not in self.given:
            rows, _ = self.rows(found, frozenset(self.groups(found)))
            found_names: set[Any] = set()
            for row in rows:
                out = row.out[0]
                if isinstance(out, Gives):
                    found_names.add(out.called)
                elif isinstance(out, words.Answer):
                    found_names.update((out.code, str(out.code)))
                    if out.case_name:
                        found_names.add(out.case_name)
            for target in self.chain(found):
                for validator in validators_of(target).values():
                    for violation in validator.violations():
                        if isinstance(violation.outcome, Gives):
                            found_names.add(violation.outcome.called)
            self.given[id(found)] = found_names
        return self.given[id(found)]

    def writes(self, element: Any) -> list[Any]:
        """Every state that moves when an element runs, whatever the layer that moves it."""
        rows, _ = self.rows(element, frozenset(self.groups(element)))
        return list({id(each.state): each.state for row in rows for each in row.out if isinstance(each, Writes)}.values())

    def _keep_unfolded(self, found: Any, groups: dict[Key, Group]) -> set[int]:
        extra = self._record_state_of(found)
        if extra is None:
            return set()
        record = extra[1].of
        return {idx for idx, (key, grp) in enumerate(groups.items()) if key == extra[0] or record in grp.links}

    def rows(self, element: Any, vary: frozenset[Key]) -> tuple[list[Row], int]:
        """The cases of one element, a value for each of its groups in order, and how many combinations they fold."""
        found, groups = self.library.find(element), self.groups(element)
        if self.outside(found):
            return [Row((), (Gives(ANSWERED),))], 1
        known = id(found), frozenset(vary & groups.keys())
        if known not in self.known:
            here = {key: frozenset(group.names if key in vary else group.names[:1]) for key, group in groups.items()}
            extra_state = self._record_state_of(found)
            eff = self.effective_declared(found)
            is_self = self._uses_self_of(found)
            matched_names = set[str]() if is_self else self._match_subjects(found)
            read_set = self.read_params.setdefault(id(found), set())
            own_keys = {(found.__name__, n) for n in eff}
            extra_key = extra_state[0] if extra_state and extra_state[0] in groups and extra_state[0] not in own_keys else None
            told: list[Row] = []
            for parts in product(*self.parts(found, here, vary)):
                if extra_key is not None:
                    for state_name in here[extra_key]:
                        if (row := self.told(found, {**here, extra_key: frozenset({state_name})}, parts,
                                             eff=eff, read_set=read_set, is_self=is_self, matched_names=matched_names)):
                            told.append(row)
                elif (row := self.told(found, here, parts,
                                       eff=eff, read_set=read_set, is_self=is_self, matched_names=matched_names)):
                    told.append(row)
            unfolded = self._keep_unfolded(found, groups)
            unseen_entries = self._unseen_for(found)
            bucket_of = row_bucket_key(found, groups, {}, unseen_entries)
            self.known[known] = merged(told, len(groups), keep=unfolded, bucket_of=bucket_of), sum(prod(len(each) for each in row.values) for row in told)
        return self.known[known]

    def parts(self, found: Any, here: dict[Key, frozenset[str]], vary: frozenset[Key]) -> Iterator[list[tuple[dict[Key, frozenset[str]], Any]]]:
        """For each thing an element declares, every value it can take with what that fixes below."""
        eff = self.effective_declared(found)
        read_set = self.read_params.setdefault(id(found), set())
        role = getattr(found, "role", None)
        actors = (role if isinstance(role, tuple) else (role,)) if role is not None else ()
        actor_map = {a.role: a for a in actors if isinstance(a, words.Actor)}
        for name, each in eff.items():
            own = (found.__name__, name)
            group = each if isinstance(each, Group) else each.lost
            mine = [value for value in group.values() if value.name in here.get(own, (ANSWERED,))]
            if name == "actor" and isinstance(each, Group) and issubclass(found, (words.Screen, words.Frame)):
                yield [
                    ({own: frozenset({v.name})}, None if v.name == "anyone" else ActorValue(group, v.name, actor_map.get(v.name)))
                    for v in mine
                ]
                continue
            if isinstance(each, Group) or each.state:
                yield [({own: frozenset({value.name})}, TrackedValue(group, value.name, read_set, name)) for value in mine]
                continue
            if each.collapse:
                yield [({own: frozenset({value.name})}, Came(self, each, (Gives(value.name),), read_set=read_set, param=name)) for value in mine]
                continue
            below = list(self.groups(each.element))
            rows, _ = self.rows(each.element, vary)
            if issubclass(self.library.find(each.element), INTERFACES):
                rows = merged([replace(row, out=row.out[:1]) for row in rows], len(below))
            fixed = {own: frozenset({ANSWERED})} if own in here else {}
            yield [({**fixed, **dict(zip(below, row.values, strict=True))}, Came(self, each, row.out, read_set=read_set, param=name)) for row in rows] + [
                ({own: frozenset({value.name})}, Came(self, each, (Gives(value.name),), lost=True, read_set=read_set, param=name))
                for value in mine if value.name != ANSWERED
            ]

    def told(
        self,
        found: Any,
        here: dict[Key, frozenset[str]],
        parts: tuple[tuple[dict[Key, frozenset[str]], Any], ...],
        *,
        eff: dict[str, Group | From] | None = None,
        read_set: set[str] | None = None,
        is_self: bool | None = None,
        matched_names: set[str] | None = None,
    ) -> Row | None:
        """What comes out of one choice of values, or None when they never meet."""
        eff = self.effective_declared(found) if eff is None else eff
        read_set = self.read_params.setdefault(id(found), set()) if read_set is None else read_set
        is_self = self._uses_self_of(found) if is_self is None else is_self
        fixed = dict(here)
        for held, _ in parts:
            fixed |= {key: fixed[key] & values for key, values in held.items()}
        if not all(fixed.values()):
            return None
        sent: dict[str, Any] = {}
        typed_effects: list[tuple[str, Any, tuple[Outcome, ...]]] = []
        for name, (_, value) in zip(eff, parts, strict=True):
            if not isinstance(value, Came):
                sent[name] = value
                continue
            head = value._out[0]
            if not value._link.collapse and isinstance(head, (Gives, words.Answer)) and type(head) not in (Gives, words.Answer):
                inst = copy(head)
                object.__setattr__(inst, "_ostler_read_set", read_set)
                object.__setattr__(inst, "_ostler_param", name)
                object.__setattr__(inst, "_ostler_touched", False)
                sent[name] = inst
                typed_effects.append((name, inst, value._out[1:]))
            elif not value._link.collapse and value._lost and head == Gives("unreachable"):
                sent[name] = TrackedValue(value._link.lost, "unreachable", read_set, name)
            else:
                sent[name] = Came(self, value._link, value._out, read_set=read_set, param=name)
        touched_attrs: set[str] = set()
        out = self.called(found, sent, read_set=read_set, touched=touched_attrs, is_self=is_self)
        if isinstance(out[0], Impossible):
            return None
        if matched_names is None:
            matched_names = set[str]() if is_self else self._match_subjects(found)
        carried = collect_effects(found, sent, typed_effects, out, read_set, touched_attrs, matched_names, is_self=is_self)
        return Row(tuple(fixed.values()), (out[0], *carried, *out[1:]))

    def called(
        self,
        found: Any,
        sent: dict[str, Any],
        *,
        read_set: set[str] | None = None,
        touched: set[str] | None = None,
        is_self: bool | None = None,
    ) -> tuple[Outcome, ...]:
        try:
            out = invoke_result(found, sent, read_set=read_set, touched=touched, is_self=is_self)
        except Exception as error:
            with_these = ", ".join(f"{name} is {said(value)}" for name, value in sent.items())
            raise BookError(f"{found.__name__}.result fails when {with_these}: {error}") from error
        given = tuple(each.handed_on() if isinstance(each, Came) else each for each in (out if isinstance(out, tuple) else (out,)))
        if wrong := misplaced(found, given):
            raise BookError(f"{found.__name__}.result {wrong}")
        return given

    def validation_rows(self, element: Any) -> tuple[ValidationRow, ...]:
        """Evaluate every `Validate(...)` stage reachable from `element` one field violation at a time."""
        found = self.library.find(element)
        rows: list[ValidationRow] = []
        for target in self.chain(found):
            for validator in validators_of(target).values():
                for violation in validator.violations():
                    surface_outcome = str(self._bubble_outcome(found, target, violation.outcome))
                    rows.append(ValidationRow(violation.field_name, violation.label, violation.kind, surface_outcome))
        return tuple(rows)

    def refusals(self, element: Any, sent: Mapping[str, Any]) -> list[Outcome]:
        """What comes out of an element for each limit of a field that the values sent break."""
        found = self.library.find(element)
        return [self._bubble_outcome(found, target, validator.outcome_for(name, kind))
                for target in self.chain(found) for validator in validators_of(target).values()
                for name, field in validator.fields.items() if (kind := broken_limit(field, sent.get(name))) is not None]

    def _bubble_outcome(self, current: Any, origin: Any, outcome: Outcome) -> Outcome:
        if current is origin:
            return outcome
        sent: dict[str, Any] = {}
        for name, each in self.effective_declared(current).items():
            if isinstance(each, Group):
                sent[name] = Value(each, each.names[0])
            elif isinstance(each, From):
                child = self.library.find(each.element)
                if origin in list(self.chain(child)):
                    child_out = self._bubble_outcome(child, origin, outcome)
                    sent[name] = self._given(each, child_out)
                else:
                    child_rows, _ = self.rows(child, frozenset())
                    sent[name] = self._given(each, *(child_rows[0].out if child_rows else (Gives(ANSWERED),)))
        return self.called(current, sent)[0]

    def _given(self, link: From, *out: Outcome) -> Any:
        """What `link` hands to `result`: the typed outcome itself, or a stand-in compared by name."""
        head = out[0]
        if not link.collapse and isinstance(head, (Gives, words.Answer)) and type(head) not in (Gives, words.Answer):
            return head
        return Came(self, link, out)

    def cases(
        self,
        element: Any,
        vary: Iterable[Key] | None = None,
        *,
        bucket_of: Any = None,
    ) -> Cases:
        groups = self.groups(element)
        wanted = frozenset(groups if vary is None else vary)
        rows, total = self.rows(element, wanted)
        at = [place for place, key in enumerate(groups) if key in wanted]
        varied = {key: group for key, group in groups.items() if key in wanted}
        projected = [replace(row, values=tuple(row.values[place] for place in at)) for row in rows]
        if bucket_of is not None:
            projected = merged(projected, len(varied), keep=self._keep_unfolded(self.library.find(element), varied), bucket_of=bucket_of)
        vrows = self.validation_rows(element) if vary is None else ()
        return Cases(
            self.library.find(element),
            varied,
            {key: group for key, group in groups.items() if key not in wanted},
            total,
            projected,
            validation_rows=vrows,
        )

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
        return any(
            one.outcome != other.outcome and all(
                place == at or mine & theirs for place, (mine, theirs) in enumerate(zip(one.values, other.values, strict=True))
            )
            for number, one in enumerate(found.rows) for other in found.rows[:number]
        )


__all__ = ["APART", "Cases", "INTERFACES", "Key", "Reader", "Row", "ValidationRow", "address_of", "cell", "listing", "merged", "names_of", "tested"]
