"""Value wrappers, implicit surface groups, and row folding helpers for `cases.py`."""

from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Mapping
from dataclasses import dataclass
from inspect import signature
from types import FunctionType
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.conditions import States
from ostler.servicebook.effects import UNREACHABLE, is_unreachable
from ostler.servicebook.states import Answer, Condition, From, Gives, Group, Impossible, Outcome, Value, Writes, declared, said
from ostler.servicebook.trust import Key


@dataclass(frozen=True)
class Row:
    values: tuple[frozenset[str], ...]
    out: tuple[Outcome, ...]

    @property
    def outcome(self) -> str:
        return "; ".join(dict.fromkeys(str(each) for each in self.out))


class ActorValue(Value):
    """Actor passed into `Screen.result(actor, ...)` or `Frame.result(actor, ...)`."""

    def __init__(self, group: Group, name: str, actor: Any) -> None:
        super().__init__(group, name)
        self.actor = actor
        self.email = "{actor.email}"

    def __eq__(self, other: object) -> bool:
        if other is None:
            return self.actor is None
        if isinstance(other, words.Actor):
            return self.actor is other or self.name == other.role
        return super().__eq__(other)

    def __hash__(self) -> int:
        return hash(self.name)


class TrackedValue(Value):
    """A Value that records when `result()` compares or stringifies it."""

    def __init__(self, group: Group, name: str, read_set: set[str], param: str) -> None:
        super().__init__(group, name)
        self._read_set, self._param = read_set, param

    def __eq__(self, other: object) -> bool:
        self._read_set.add(self._param)
        return super().__eq__(other)

    def __hash__(self) -> int:
        return hash(self.name)

    def __str__(self) -> str:
        self._read_set.add(self._param)
        return super().__str__()


class LostValue(TrackedValue):
    """The value `result` sees when the element below never answered. `result` may give it on as its own outcome."""

    def handed_on(self) -> Outcome:
        self._read_set.add(self._param)
        return Gives(self.name)


class Came:
    """What an element below gave, as `result` sees it. It keeps whether `result` looked at it."""

    def __init__(
        self,
        reader: Any,
        link: From,
        out: tuple[Outcome, ...],
        lost: bool = False,
        read_set: set[str] | None = None,
        param: str = "",
    ) -> None:
        self._reader, self._link, self._out, self._lost, self._looked = reader, link, out, lost, False
        self._read_set, self._param = read_set, param

    def _mark(self) -> None:
        self._looked = True
        if self._read_set is not None and self._param:
            self._read_set.add(self._param)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        self._mark()
        return getattr(self._out[0], name)

    def __eq__(self, other: object) -> bool:
        self._mark()
        if is_unreachable(other):
            other = UNREACHABLE
        here = self._out[0]
        if isinstance(here, Gives) and here.called == other:
            return True
        if isinstance(here, words.Answer) and other in (here.code, here.case_name, str(here.code)):
            return True
        allowed = set(self._link.collapse) if self._link.collapse else {*self._link.lost.names[1:], *self._reader.names(self._link.element)}
        if other not in allowed:
            raise ValueError(
                f"{self._link.name} is compared with {other!r}, and it is one of: {', '.join(sorted(str(a) for a in allowed)) or 'nothing'}"
            )
        return False

    def __hash__(self) -> int:
        """The hash of what `==` compares, so a set finds it too."""
        self._mark()
        here = self._out[0]
        return hash(here.called if isinstance(here, Gives) else self._out)

    def __str__(self) -> str:
        self._mark()
        return str(self._out[0])

    def handed_on(self) -> Outcome:
        self._mark()
        return self._out[0]

    def effects(self) -> tuple[Outcome, ...]:
        """What else it did, when `result` looked at it."""
        return self._out[1:] if self._looked else ()


def uses_self(element: Any) -> bool:
    """Whether `element.result` is a standard instance method `def result(self)`."""
    result = getattr(element, "result", None)
    if result is None:
        return False
    return list(signature(result).parameters) == ["self"]


def self_attrs(element: Any) -> set[str]:
    """Attribute names `element.result` reads of itself, in its own body or in a helper, a method or a parent it hands itself to."""
    attrs: set[str] = set()
    seen: set[FunctionType] = set()
    ahead = [(each, "self") for each in _defined(element, "result")]
    while ahead:
        function, me = ahead.pop()
        if function in seen:
            continue
        seen.add(function)
        try:
            tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
        except (OSError, TypeError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == me:
                attrs.add(node.attr)
                ahead += [(each, "self") for each in _defined(element, node.attr)]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                ahead += _handed(function.__globals__.get(node.func.id), node, me)
    return attrs


def _defined(element: Any, name: str) -> list[FunctionType]:
    """The method an element answers to, and the ones of its parents that it calls through `super`."""
    found: list[FunctionType] = []
    for each in inspect.getmro(element):
        method = vars(each).get(name)
        if isinstance(method, FunctionType):
            found.append(method)
            if "super" not in method.__code__.co_names:
                break
    return found


def _handed(helper: object, call: ast.Call, me: str) -> list[tuple[FunctionType, str]]:
    """The helper a call hands the element itself to, with the name the helper gives it."""
    if not isinstance(helper, FunctionType):
        return []
    names = list(signature(helper).parameters)
    given = [*zip(names, call.args, strict=False), *((each.arg, each.value) for each in call.keywords if each.arg)]
    return [(helper, name) for name, value in given if isinstance(value, ast.Name) and value.id == me]


def actor_group(element: Any) -> Group | None:
    """Implicit `actor` group for `Screen` or `Frame` whose `result` reads `actor` or `self.actor`."""
    result = getattr(element, "result", None)
    if result is None or not issubclass(element, (words.Screen, words.Frame)):
        return None
    params = list(signature(result).parameters)
    reads_actor = "actor" in params or (params == ["self"] and "actor" in self_attrs(element))
    if not reads_actor or "actor" in declared(element):
        return None
    role = getattr(element, "role", None)
    if role is None:
        names: tuple[str, ...] = ("anyone", "signed in")
    else:
        actors = [a for a in (role if isinstance(role, tuple) else (role,)) if isinstance(a, words.Actor)]
        names = (*(a.role for a in actors), "anyone", "wrong role") if actors else ("signed in", "anyone", "wrong role")
    group = Group(*dict.fromkeys(names), alone="who opens the screen")
    group.name = "actor"
    return group


def implicit_sends(element: Any) -> From | None:
    """Implicit `sends` From-link for `Interaction` whose `result` reads `sends` or `self.sends`."""
    result = getattr(element, "result", None)
    if result is None or not issubclass(element, words.Interaction):
        return None
    target = getattr(element, "sends", None)
    params = list(signature(result).parameters)
    reads_sends = "sends" in params or (params == ["self"] and "sends" in self_attrs(element))
    if target is None or not reads_sends or "sends" in declared(element):
        return None
    link = From(target)
    link.name = link.lost.name = "sends"
    return link


def record_state_group(element: Any) -> tuple[Key, Group] | None:
    """Auto-derived `Record.state` group for mutating operations taking `Record.id`."""
    if not (isinstance(element, type) and issubclass(element, words.Operation)):
        return None
    if issubclass(element, words.Endpoint) and element.route.upper().startswith(("GET ", "HEAD ")):
        return None
    for field in (getattr(element, "takes", None) or {}).values():
        owner = getattr(field, "owner", None)
        if isinstance(owner, type) and issubclass(owner, words.Record):
            states = getattr(owner, "state", None)
            if isinstance(states, States) and getattr(field, "name", "") == "id":
                group = Group(*states.names, of=owner, alone="record lifecycle state")
                group.name = "state"
                return (owner.__name__, "state"), group
    return None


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


def match_subjects(found: Any) -> set[str]:
    """Parameter names used as the subject of a `match` statement inside `found.result`."""
    subjects: set[str] = set()
    result_fn = getattr(found, "result", None)
    if result_fn is None:
        return subjects
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(result_fn)))
    except (OSError, TypeError, SyntaxError):
        return subjects
    for node in ast.walk(tree):
        if isinstance(node, ast.Match) and isinstance(node.subject, ast.Name):
            subjects.add(node.subject.id)
    return subjects


def invoke_result(
    found: Any,
    sent: dict[str, Any],
    *,
    read_set: set[str] | None = None,
    touched: set[str] | None = None,
    is_self: bool | None = None,
) -> Any:
    """Invoke `found.result`: instantiating `found` when `result` takes `self`, or calling directly otherwise."""
    if uses_self(found) if is_self is None else is_self:
        instance = object.__new__(found)
        object.__setattr__(instance, "_ostler_values", sent)
        object.__setattr__(instance, "_ostler_read_set", read_set)
        object.__setattr__(instance, "_ostler_touched_attrs", touched)
        return found.result(instance)
    return found.result(**sent)


def collect_effects(
    found: Any,
    sent: dict[str, Any],
    typed_effects: list[tuple[str, Any, tuple[Outcome, ...]]],
    out: tuple[Outcome, ...],
    read_set: set[str],
    touched_attrs: set[str],
    matched_names: set[str],
    *,
    is_self: bool | None = None,
) -> list[Outcome]:
    """Collect side effects from every child outcome that `found.result` actually inspected."""
    if uses_self(found) if is_self is None else is_self:
        carried = [
            each
            for name, came in sent.items()
            if isinstance(came, Came) and (came._looked or name in touched_attrs)
            for each in came._out[1:]
        ]
        for name, _, extras in typed_effects:
            if name in touched_attrs:
                carried.extend(extras)
        return carried
    carried = [each for came in sent.values() if isinstance(came, Came) for each in came.effects()]
    short_circuited = any(inst is out[0] for _, inst, _ in typed_effects)
    for name, inst, extras in typed_effects:
        if inst is out[0]:
            read_set.add(name)
            object.__setattr__(inst, "_ostler_touched", True)
        elif name in matched_names:
            read_set.add(name)
            if not short_circuited:
                object.__setattr__(inst, "_ostler_touched", True)
        if getattr(inst, "_ostler_touched", False):
            carried.extend(extras)
    return carried


def merged(
    rows: list[Row],
    width: int,
    *,
    keep: set[int] | None = None,
    bucket_of: Any = None,
) -> list[Row]:
    """Fold values that change nothing, never folding kept columns or crossing `(bucket, proven_in)`."""
    frozen = keep or set()
    items = [(row, row.outcome) for row in rows]
    size = len(items) + 1
    while len(items) < size:
        size = len(items)
        for at in reversed(range(width)):
            if at in frozen:
                continue
            folded: dict[tuple[Any, ...], tuple[Row, str]] = {}
            for row, outcome in items:
                bkey = bucket_of(row) if bucket_of is not None else None
                key = (row.values[:at], row.values[at + 1 :], outcome, bkey)
                same = folded.get(key)
                if same is None:
                    folded[key] = (Row((*key[0], row.values[at], *key[1]), row.out), outcome)
                else:
                    same_row, _ = same
                    folded[key] = (Row((*key[0], same_row.values[at] | row.values[at], *key[1]), same_row.out), outcome)
            items = list(folded.values())
    return [row for row, _ in items]


def replies(answer: Any) -> frozenset[str]:
    """The names an answer goes by where a caller folds the answers of a call."""
    return frozenset({str(answer.case_name), str(answer.code)}) if isinstance(answer, Answer) else frozenset()


def unsent(group: Group, fixed: Mapping[int, set[str]]) -> bool:
    """Whether a value is neither the caller's to give nor a state the play keeps."""
    return id(group) not in fixed and not kept(group)


def kept(group: Group) -> bool:
    return isinstance(group.of, type) and issubclass(group.of, words.State)


def about_what_is_kept(group: Group) -> bool:
    """Whether a value is about what the service keeps, and not about who asks."""
    if isinstance(group, Condition):
        return not any(isinstance(each, words.Actor) for each in group.bindings.values())
    return isinstance(group.of, type) and issubclass(group.of, words.State) and not isinstance(group.of.copy_of, words.Flag)
