"""Additional format v1 and surrounding declarations re-exported by `ostler.book`."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, ClassVar, Generic, TypeVar, get_args, get_origin

from ostler.servicebook.conditions import CaseTarget, StateValue, States
from ostler.servicebook.proving import FixtureCall
from ostler.servicebook.states import Answer

TRecord = TypeVar("TRecord")
TWhere = TypeVar("TWhere")


def defined_in() -> str:
    return str(sys._getframe(2).f_globals.get("__name__", ""))


@dataclass(frozen=True)
class Viewport:
    """A page size a step plays at, such as a phone's. The app lays its pages out for it, and a phase may hold only there."""

    name: str
    width: int
    height: int


class Image:
    """Declares an image file answer and its expected pixel side."""

    def __init__(self, *, side: int | Callable[..., int]) -> None:
        self.side = side


class Environment:
    """Declares a deployed environment a book can be played against."""

    def __init__(
        self,
        name: str,
        *,
        addresses: Mapping[str, str],
        secrets: Mapping[str, str] | None = None,
        accounts: Mapping[str, str] | None = None,
    ) -> None:
        self.name = name
        self.addresses = dict(addresses)
        self.secrets = dict(secrets or {})
        self.accounts = dict(accounts or {})


def derived[F: Callable[..., Any]](fn: F) -> F:
    """Marks a function as a value computed from records rather than stored."""
    fn.__dict__["_ostler_derived"] = True
    return fn


class Request:
    def __init__(self, of: Any, actor: Any, sends: dict[str, Any], *, expect: Any = None) -> None:
        if isinstance(expect, type) and issubclass(expect, Answer):
            expect = expect._answer_name or expect.__name__
        self.of, self.actor, self.sends, self.expect = of, actor, sends, expect


class Ref:
    """Something another book declares, looked up when the play needs it."""

    def __init__(self, dependency: Dependency, name: str) -> None:
        self.dependency, self.name = dependency, name

    def __call__(self, **sends: Any) -> Any:
        return FixtureCall(self, sends)

    def by(self, actor: Any, /, *, expect: str | None = None, **sends: Any) -> Any:
        return Request(self, actor, sends, expect=expect)


class Dependency:
    def __init__(self, book: str, *, settings: Sequence[str] = (), stood_in_by: str | None = None) -> None:
        self.book, self.settings, self.stood_in_by = book, tuple(settings), stood_in_by

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return Ref(self, name)


class _UnreachableMeta(type):
    def __instancecheck__(cls, instance: object) -> bool:
        if super().__instancecheck__(instance):
            return True
        raw = getattr(instance, "__dict__", None)
        if isinstance(raw, dict) and raw.get("name") == "unreachable":
            if "_read_set" in raw and "_param" in raw:
                raw["_read_set"].add(raw["_param"])
            return True
        return False


class Unreachable(metaclass=_UnreachableMeta):
    _unreachable_marker: ClassVar[bool] = True

    def __init__(self, dependency: Dependency | None = None) -> None:
        self.dependency = dependency


class Call:
    def __init__(
        self,
        target: Any,
        operation: str | None = None,
        *,
        sends: Mapping[str, Any] | None = None,
        refused: Mapping[Any, Answer] | None = None,
    ) -> None:
        if operation is None:
            self.dependency: Any = None
            self.operation: Any = target
        else:
            self.dependency, self.operation = target, operation
        self.sends, self.refused = dict(sends or {}), dict(refused or {})


class Flag:
    def __init__(self, name: str, *, turned_by: Any) -> None:
        self.name, self.turned_by = name, turned_by


class Unseen:
    made: ClassVar[list[Unseen]] = []

    def __init__(
        self,
        of: Any = None,
        why: str = "",
        *,
        kind: str | None = None,
        proven_in: str | None = None,
    ) -> None:
        self.of, self.why, self.kind, self.proven_in, self.module = of, why, kind, proven_in, defined_in()
        if of is not None:
            Unseen.made.append(self)


class Actor:
    def __init__(
        self,
        role: str,
        *,
        about: str = "",
        made_by: Any = None,
        signs_in: Any = None,
        sign_in_screen: Any = None,
        told: Mapping[str, Any] | None = None,
        fresh: bool = False,
    ) -> None:
        self.about, self.role, self.made_by, self.signs_in = about, role, made_by, signs_in
        self.sign_in_screen, self.told, self.fresh = sign_in_screen, dict(told or {}), fresh

    def __call__(self, actor: Any = None, /, *, expect: Any = None, **sends: Any) -> Any:
        return Request(self, actor, sends, expect=expect)


class Grant:
    def __init__(self, who: Any, *may: str) -> None:
        self.who, self.may = who, may


class Element:
    source: ClassVar[Any] = ""

    def __getattribute__(self, name: str) -> Any:
        if not name.startswith("_"):
            raw = object.__getattribute__(self, "__dict__")
            vals = raw.get("_ostler_values")
            if vals is not None and name in vals:
                read_set = raw.get("_ostler_read_set")
                if read_set is not None:
                    read_set.add(name)
                touched = raw.get("_ostler_touched_attrs")
                if touched is not None:
                    touched.add(name)
                return vals[name]
        return super().__getattribute__(name)

    @classmethod
    def sentence(cls) -> str:
        return " ".join((cls.__doc__ or "").split())

    @classmethod
    def case(cls, **values: Any) -> CaseTarget:
        return CaseTarget(cls, tuple(values.items()))


class Resource(Element):
    kind: ClassVar[str] = ""
    runs: ClassVar[Any] = None
    sends_to: ClassVar[Mapping[str, Any]] = {}
    allows: ClassVar[tuple[Grant, ...]] = ()


class _StateMeta(type):
    def __getattr__(cls, name: str) -> StateValue:
        if name.startswith("__"):
            raise AttributeError(name)
        permitted = cls.__dict__.get("permitted", ())
        if name in permitted:
            return StateValue(cls, name)
        raise AttributeError(name)


class State(Element, Generic[TRecord, TWhere], metaclass=_StateMeta):
    where: ClassVar[Any] = None
    each: ClassVar[Any] = None
    copy_of: ClassVar[Any] = None
    permitted: ClassVar[tuple[str, ...]] = ()
    starts: ClassVar[str] = ""
    state: ClassVar[States | None] = None

    def __init_subclass__(cls, **rest: Any) -> None:
        super().__init_subclass__(**rest)
        for base in getattr(cls, "__orig_bases__", ()):
            if get_origin(base) is State:
                args = get_args(base)
                if len(args) >= 1 and cls.__dict__.get("each") is None and isinstance(args[0], type):
                    cls.each = args[0]
                if len(args) >= 2 and cls.__dict__.get("where") is None and args[1] is not Any and args[1] is not type(None):
                    cls.where = args[1]
        val_type = cls.__dict__.get("Value")
        if not cls.__dict__.get("permitted") and isinstance(val_type, type) and issubclass(val_type, StrEnum):
            cls.permitted = tuple(member.value for member in val_type)
