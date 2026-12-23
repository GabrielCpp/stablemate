"""What can vary in an element of a book, and what can come out of it."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from inspect import signature
from typing import Any

from ostler.servicebook.conditions import StateValue, States, field_violation_specs
from ostler.servicebook.effects import (
    UNREACHABLE,
    Answer,
    Gives,
    GoesTo,
    Impossible,
    InBrowser,
    InMemory,
    Logs,
    Nothing,
    Outcome,
    Sends,
    Shows,
    Writes,
    held_in,
    is_unreachable,
    said,
    told,
)

MISSING, EMPTY, GIVEN, ANSWERED = "missing", "empty", "given", "answered"


def normalize_lost(item: Any) -> str:
    if is_unreachable(item):
        return UNREACHABLE
    return str(item)


class Value:
    """One value of one group. It compares with the names its group declares, and refuses any other."""

    def __init__(self, group: Group, name: str) -> None:
        self.group, self.name = group, name

    @property
    def samples(self) -> tuple[str, ...]:
        return self.group.samples.get(self.name, ())

    def __eq__(self, other: object) -> bool:
        if is_unreachable(other):
            other = UNREACHABLE
        if isinstance(other, Value):
            return self.name == other.name
        if isinstance(other, str) and other in self.group.names:
            return self.name == other
        raise ValueError(f"{self.group.name} is compared with {other!r}, and it is one of: {', '.join(self.group.names)}")

    def __hash__(self) -> int:
        return hash(self.name)

    def __bool__(self) -> bool:
        raise ValueError(f"{self.group.name} is read as true or false: compare it with one of {', '.join(self.group.names)}")

    def __str__(self) -> str:
        return self.samples[0] if self.samples else f"<{self.group.name}>"


class Group:
    """What can vary, as the few named values that behave apart. The first name is the normal one."""

    name = ""

    def __init__(self, *names: str, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        self.names, self.of, self.alone = names, of, alone
        self.code = (code,) if isinstance(code, str) else tuple(code)
        self.samples: dict[str, tuple[str, ...]] = {}
        self.failures: tuple[str, ...] = ()

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @property
    def links(self) -> tuple[Any, ...]:
        """Every element this follows."""
        return () if self.of is None else (self.of,)

    def values(self) -> list[Value]:
        return [Value(self, name) for name in self.names]

    def meets(self, given: Any) -> set[str]:
        """The names a value given by a caller may go by. None is a value left out."""
        if given is None:
            return {MISSING if MISSING in self.names else self.names[0]}
        return {given} if given in self.names else {self.names[0]}


class OneOf(Group):
    """A closed set of named values, the normal one first."""

    def __init__(self, *names: str, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        unnamed = [each for each in names if not isinstance(each, str)]
        if unnamed:
            raise ValueError(f"OneOf names its values in text, and {unnamed[0]!r} is none: "
                             f"write a Condition that binds a name to Carries(<field>={unnamed[0]!r})")
        super().__init__(*names, of=of, alone=alone, code=code)


class Carries:
    """What a request carries that makes one value of a condition: plain values, and the id of a record a fixture makes, at any depth."""

    def __init__(self, **sends: Any) -> None:
        if not sends:
            raise ValueError("Carries requires at least one field the request sends")
        self.sends = sends

    def made_by(self, asked: Mapping[str, Any]) -> bool:
        return all(name in asked and _carries(value, asked[name]) for name, value in self.sends.items())

    def fields(self) -> list[Any]:
        """The fields of records that stand for a value the play has yet to make."""
        return list(_fields(self.sends))

    def supplied(self, made: Callable[[Any], Any]) -> dict[str, Any]:
        """What the request sends, with each field replaced by the value made for it."""
        return {name: _supplied(value, made) for name, value in self.sends.items()}


def _is_field(value: Any) -> bool:
    return all(hasattr(value, each) for each in ("owner", "name", "one_of"))


def _fields(value: Any) -> Iterator[Any]:
    if _is_field(value):
        yield value
    elif isinstance(value, dict | list | tuple):
        for each in value.values() if isinstance(value, dict) else value:
            yield from _fields(each)


def _supplied(value: Any, made: Callable[[Any], Any]) -> Any:
    if _is_field(value):
        return made(value)
    if isinstance(value, dict):
        return {name: _supplied(each, made) for name, each in value.items()}
    return [_supplied(each, made) for each in value] if isinstance(value, list | tuple) else value


def _carries(value: Any, given: Any) -> bool:
    """Whether a request gave the value, where any single value may stand for a field."""
    if _is_field(value):
        return given is not None and not isinstance(given, dict | list | tuple)
    if isinstance(value, dict) and isinstance(given, Mapping):
        return value.keys() == given.keys() and all(_carries(each, given[name]) for name, each in value.items())
    if isinstance(value, list | tuple) and isinstance(given, list | tuple):
        return len(value) == len(given) and all(map(_carries, value, given))
    return _written(value) == _written(given)


def _written(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=repr)


class Condition(Group):
    """Per-request, per-actor, or relational precondition with every value explicitly bound to its setup proof."""

    def __init__(self, bindings: Mapping[str, Any], *, code: str | Sequence[str] = ()) -> None:
        if not bindings:
            raise ValueError("Condition requires at least one named value")
        super().__init__(*bindings.keys(), code=code)
        self.bindings = dict(bindings)

    @property
    def links(self) -> tuple[Any, ...]:
        seen: dict[int, Any] = {}
        for proof in self.bindings.values():
            target = proof.owner if isinstance(proof, (StateValue, States)) else proof
            if isinstance(target, States) and target.owner is not None:
                target = target.owner
            if target is not None and not isinstance(target, (str, int, float, bool, Carries)):
                seen[id(target)] = target
        return tuple(seen.values())

    def carried(self, asked: Mapping[str, Any]) -> str | None:
        """The value whose fields a request carries, the one that names the most fields first, and then the one that leaves the fewest open."""
        made = [(len(each.sends), -len(each.fields()), name) for name, each in self.bindings.items() if isinstance(each, Carries) and each.made_by(asked)]
        return max(made)[-1] if made else None


class FieldGroup(Group):
    """Adapts a Field declared directly on an Action or surface into a varying group."""

    def __init__(self, field: Any, name: str) -> None:
        specs = field_violation_specs(field)
        base = tuple(field.one_of) if getattr(field, "one_of", ()) else (GIVEN,)
        names = tuple(dict.fromkeys((*base, *(label for label, _ in specs))))
        super().__init__(*names, of=getattr(field, "owner", None), alone="caller field input", code=getattr(field, "code", ()))
        self.field = field
        self.name = name


class Newest(Group):
    """The newest records a state holds, cut at a limit, or one of the ways they cannot be read."""

    def __init__(self, state: Any, *lost: str, most: int, code: str | Sequence[str] = ()) -> None:
        super().__init__("some", "none", str(most), f"{most + 1}, the oldest cut", *lost, of=state, code=code)
        self.most, self.failures = most, lost


class Text(Group):
    """Words of any kind. Only these differences between two texts count, and any other text is `given`."""

    def __init__(self, *, longest: int | None = None, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        sized = () if longest is None else ("longest", "too long")
        super().__init__(GIVEN, EMPTY, *sized, of=of, alone=alone, code=code)
        self.longest = longest
        if longest is not None:
            self.samples = {"longest": (f"{longest} characters",), "too long": (f"{longest + 1} characters",)}

    def meets(self, given: Any) -> set[str]:
        if given is None or given == "":
            return {EMPTY}
        if self.longest is None or len(str(given)) < self.longest:
            return {GIVEN}
        return {"longest" if len(str(given)) == self.longest else "too long"}


class Whole(Group):
    """A whole number between two limits, tried at each limit and one step past it."""

    def __init__(self, *, least: int, most: int, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        super().__init__(GIVEN, "too low", "too high", "not a number", of=of, alone=alone, code=code)
        self.least, self.most = least, most
        self.samples = {GIVEN: (str(least), str(most)), "too low": (str(least - 1),), "too high": (str(most + 1),)}

    def meets(self, given: Any) -> set[str]:
        if given is None:
            return super().meets(given)
        try:
            number = int(given)
        except ValueError:
            return {"not a number"}
        return {"too low" if number < self.least else "too high" if number > self.most else GIVEN}


class Matches(Group):
    """A filter on one field of a list that is cut at a limit. With a default, it is normally left out."""

    def __init__(self, field: Any, *, default: str | None = None, code: str | Sequence[str] = ()) -> None:
        left_out = () if default is None else (default,)
        super().__init__(*left_out, "in the list", "only past the cut", "nowhere", of=field.owner, code=code)
        self.default = default

    def meets(self, given: Any) -> set[str]:
        return {self.default} if given is None and self.default else {*self.names} - {self.default}


class Typed(Group):
    """A group the caller gives by name, and can leave out."""

    def __init__(
        self, typed: str, group: Group | None = None, *,
        default: str | None = None, of: Any = None, code: str | Sequence[str] = (),
    ) -> None:
        inner = group or Text(of=of)
        names = list(dict.fromkeys((*inner.names, MISSING, EMPTY)))
        if default is not None:
            names.remove(MISSING)
            names.insert(0, MISSING)
        super().__init__(*names, of=inner.of if of is None else of, alone=inner.alone or f"the caller gives {typed}", code=code or inner.code)
        self.typed, self.default, self.samples, self.inner = typed, default, inner.samples, inner

    def meets(self, given: Any) -> set[str]:
        if given is None:
            return {MISSING}
        return {EMPTY} if given == "" else self.inner.meets(given) & {*self.names} or {self.names[0]}


class Option(Typed):
    """An option of a command."""


class Setting(Typed):
    """A variable of the environment a program starts in."""


def _normalize_collapse_item(item: Any) -> Any:
    if is_unreachable(item):
        return UNREACHABLE
    if isinstance(item, type) and issubclass(item, Answer) and item is not Answer:
        return item._answer_name or item.__name__
    if isinstance(item, type) and issubclass(item, Gives) and item is not Gives:
        return item.__name__
    return item


class From:
    """What the layer below gives: one of the states it permits, the outcome of an element, or a way neither comes."""

    name = ""

    def __init__(
        self,
        element: Any,
        *lost: Any,
        sends: Mapping[str, Any] | None = None,
        collapse: Mapping[str, Any] | None = None,
        code: str | Sequence[str] = (),
    ) -> None:
        permitted = vars(element).get("permitted") if isinstance(element, type) else None
        self.state, self.element = permitted is not None, element
        normalized = tuple(normalize_lost(item) for item in lost)
        self.sends = dict(sends or {})
        self.collapse = {
            bucket: tuple(_normalize_collapse_item(v)
                          for v in (vals if isinstance(vals, (tuple, list, set)) else (vals,)))
            for bucket, vals in (collapse or {}).items()
        }
        names = tuple(self.collapse) if self.collapse else (*((ANSWERED,) if permitted is None else permitted), *normalized)
        self.lost = Group(*names, of=element, code=code)
        self.code, self.of, self.lost.failures = self.lost.code, element, normalized

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = self.lost.name = name


def declared(element: Any) -> dict[str, Group | From]:
    """What an element says can vary, in the order it is written, its parents' first."""
    found: dict[str, Group | From] = {}
    is_record = any(cls.__name__ == "Record" for cls in getattr(element, "__mro__", ()))
    for each in reversed(getattr(element, "__mro__", ())):
        for name, value in vars(each).items():
            if isinstance(value, (Group, From)):
                found[name] = value
            elif not is_record and type(value).__name__ in ("Field", "Opaque"):
                found[name] = FieldGroup(value, name)
    return found


def mismatch(element: Any) -> str | None:
    """Why `result` cannot be called with what the element declares, or None."""
    result = getattr(element, "result", None)
    if not callable(result):
        return "declares what can vary and has no result" if declared(element) else None
    params = list(signature(result).parameters)
    if params == ["self"]:
        return None
    takes, has = set(params), set(declared(element))
    is_ui = any(cls.__name__ in ("Screen", "Frame") for cls in getattr(element, "__mro__", ()))
    is_interaction = any(cls.__name__ == "Interaction" for cls in getattr(element, "__mro__", ()))
    allowed = set(has)
    if is_ui:
        allowed.add("actor")
    if is_interaction and getattr(element, "sends", None) is not None:
        allowed.add("sends")
    extra = takes - allowed
    if extra:
        return f"has a result that takes {', '.join(sorted(extra))}, which it does not declare"
    missing = has - takes
    if missing:
        return f"declares {', '.join(sorted(missing))}, which its result does not take"
    return None


__all__ = [
    "ANSWERED", "EMPTY", "GIVEN", "MISSING", "UNREACHABLE", "Answer", "Condition", "FieldGroup", "From", "Gives",
    "GoesTo", "Group", "Impossible", "InBrowser", "InMemory", "Logs", "Matches", "Newest", "Nothing", "OneOf",
    "Option", "Outcome", "Sends", "Setting", "Shows", "Text", "Typed", "Value", "Whole", "Writes", "declared",
    "held_in", "is_unreachable", "mismatch", "normalize_lost", "said", "told",
]
