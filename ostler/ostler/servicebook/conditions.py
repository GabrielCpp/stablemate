"""Format v1 case primitives: Condition, Validate, States, StateValue, CaseTarget, and field violation rules."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

UNSEEN_KINDS = ("runtime", "device", "clock", "cost", "external")
VALIDATE_KINDS = ("missing", "type", "bounds", "one_of")
CONSTRAINED_HINTS = ("email", "url", "uri", "slug", "phone", "uuid", "token", "pattern", "regex", "ip", "cidr", "arn")


@dataclass(frozen=True)
class StateValue:
    """A typed reference to one permitted value of a State or Record.state."""

    owner: Any
    name: str

    def __str__(self) -> str:
        owner = getattr(self.owner, "owner", None) or self.owner
        label = getattr(owner, "__name__", str(owner))
        return f"{label}.{self.name}"


@dataclass(frozen=True)
class CaseTarget:
    """A typed reference to a specific case slice on an element (`Element.case(**values)`)."""

    element: type
    values: tuple[tuple[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        return dict(self.values)

    def __str__(self) -> str:
        parts = ", ".join(f"{k}={v!r}" for k, v in self.values)
        return f"{self.element.__name__}.case({parts})"


class States:
    """Names the lifecycle states of a Record, the first being the state it starts in."""

    owner: type | None = None
    name = ""

    def __init__(self, *names: str) -> None:
        if not names:
            raise ValueError("States requires at least one state name")
        self.names = tuple(names)
        self.starts = names[0]

    def __set_name__(self, owner: type, name: str) -> None:
        if self.owner is None:
            self.owner, self.name = owner, name

    def __getattr__(self, name: str) -> StateValue:
        if name.startswith("__") or name not in self.names:
            raise AttributeError(name)
        return StateValue(self, name)


@dataclass(frozen=True)
class FieldViolation:
    """One single-field limit violation emitted by a Validate stage."""

    field_name: str
    label: str
    kind: str
    outcome: Any


class Validate:
    """Independent single-field validation checks evaluated one-at-a-time before `result()`."""

    name = ""

    def __init__(
        self,
        fields: Mapping[str, Any],
        *,
        refused: Any,
        by_field: Mapping[str, Any] | None = None,
        by_kind: Mapping[str, Any] | None = None,
        defaults: Mapping[str, Any] | None = None,
        code: str | Sequence[str] = (),
    ) -> None:
        self.fields = dict(fields)
        self.refused = refused
        self.by_field = dict(by_field or {})
        self.by_kind = dict(by_kind or {})
        self.defaults = dict(defaults or {})
        self.code = (code,) if isinstance(code, str) else tuple(code)

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    def outcome_for(self, field_name: str, kind: str) -> Any:
        if field_name in self.by_field:
            return self.by_field[field_name]
        if kind in self.by_kind:
            return self.by_kind[kind]
        return self.refused

    def violations(self) -> list[FieldViolation]:
        found: list[FieldViolation] = []
        for field_name, field in self.fields.items():
            for label, kind in field_violation_specs(field):
                found.append(FieldViolation(field_name, label, kind, self.outcome_for(field_name, kind)))
        return found


def field_violation_specs(field: Any) -> list[tuple[str, str]]:
    """Every single-field violation `(label, kind)` derived from a Field's declared limits."""
    specs: list[tuple[str, str]] = []
    if getattr(field, "required", True):
        specs.append(("missing", "missing"))
    field_type = getattr(field, "type", str)
    if field_type in (int, float):
        specs.append(("not a number", "type"))
    least = getattr(field, "least", None)
    if least is not None:
        if field_type is str and least == 1:
            specs.append(("empty", "bounds"))
        elif field_type is str:
            specs.append((f"shorter than {least}", "bounds"))
        else:
            specs.append((f"below {least}", "bounds"))
    most = getattr(field, "most", None)
    if most is not None:
        if field_type is str:
            specs.append((f"longer than {most}", "bounds"))
        else:
            specs.append((f"above {most}", "bounds"))
    if getattr(field, "one_of", ()):
        specs.append(("outside allowed values", "one_of"))
    return specs


def broken_limit(field: Any, value: Any) -> str | None:
    """The kind of the declared limit a value breaks, or None when it keeps them all."""
    if value is None:
        return "missing" if getattr(field, "required", True) else None
    number = getattr(field, "type", str) in (int, float)
    if number and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return "type"
    size = value if number else len(value) if isinstance(value, str) else None
    least, most = getattr(field, "least", None), getattr(field, "most", None)
    if size is not None and (least is not None and size < least or most is not None and size > most):
        return "bounds"
    one_of = getattr(field, "one_of", ())
    return "one_of" if one_of and value not in one_of else None


def is_constrained_string(field_name: str, field: Any) -> bool:
    """Whether a string field's name indicates a format that needs an explicit `example=`."""
    if getattr(field, "type", None) is not str or getattr(field, "one_of", ()):
        return False
    lower = field_name.lower()
    return any(hint in lower for hint in CONSTRAINED_HINTS)


def validators_of(element: Any) -> dict[str, Validate]:
    """Every Validate declaration on an element, parents first."""
    found: dict[str, Validate] = {}
    for each in reversed(getattr(element, "__mro__", ())):
        found |= {name: value for name, value in vars(each).items() if isinstance(value, Validate)}
    return found
