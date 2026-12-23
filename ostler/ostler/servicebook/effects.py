"""Outcomes and storage place markers returned by book `result()` functions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, ClassVar, dataclass_transform

from ostler.servicebook.placing import Place

UNREACHABLE = "unreachable"


def is_unreachable(value: Any) -> bool:
    return isinstance(value, type) and bool(value.__dict__.get("_unreachable_marker", False))


def said(value: Any) -> str:
    if is_unreachable(value):
        return UNREACHABLE
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{name}: {said(each)}" for name, each in value.items()) + "}"
    if isinstance(value, Outcome):
        return str(value)
    raw = getattr(value, "__dict__", None)
    if isinstance(raw, dict) and "group" in raw and "name" in raw:
        return str(raw["name"])
    if getattr(type(value), "owner", "") is None and value.owner:
        return f"{value.owner.__name__}.{value.name}"
    return str(getattr(value, "__name__", value))


def told(fields: dict[str, Any]) -> str:
    return ", ".join(f"{name} {said(value)}" for name, value in fields.items())


class InMemory:
    """The memory of a program, which loses what it holds when the program stops."""

    def __init__(self, program: Any) -> None:
        self.program = program

    def __str__(self) -> str:
        return f"the memory of {said(self.program)}"


def held_in(state: Any) -> tuple[Any, ...]:
    """Every place a state is kept in."""
    where = getattr(state, "where", None)
    return () if where is None else where if isinstance(where, tuple) else (where,)


class InBrowser:
    """A place in the reader's browser. A database and its store, or a key of the local storage, let a journey read it with `kept`."""

    def __init__(self, place: str, *, database: str | None = None, store: str | None = None, key: str | None = None) -> None:
        if (database is None) != (store is None) or (key is not None and database is not None):
            raise ValueError("InBrowser() takes a database with its store, or a key, and never both")
        self.place, self.database, self.store, self.key = place, database, store, key

    def __str__(self) -> str:
        return f"{self.place} in the browser"


def stored_in(state: Any) -> InBrowser | None:
    """The browser store a state names, which a journey can read."""
    return next((each for each in held_in(state) if isinstance(each, InBrowser) and (each.store or each.key)), None)


class _OutcomeMeta(type):
    """Records when `isinstance` or `match` inspects a typed Outcome instance."""

    def __instancecheck__(cls, instance: object) -> bool:
        matched = super().__instancecheck__(instance)
        if matched:
            raw = object.__getattribute__(instance, "__dict__")
            if "_ostler_read_set" in raw:
                raw["_ostler_read_set"].add(raw["_ostler_param"])
                raw["_ostler_touched"] = True
        return matched


class Outcome(metaclass=_OutcomeMeta):
    """One thing that comes out. Its fields read as attributes, and a field it was not given is refused."""

    verb = ""

    def __init__(self, *given: Any, **fields: Any) -> None:
        self.given, self.fields = given, fields

    def __getattribute__(self, name: str) -> Any:
        if not name.startswith("_") and name not in ("given", "fields", "verb", "called", "code", "shape", "case_name", "when", "refuses", "files", "stays_open", "beside"):
            raw = object.__getattribute__(self, "__dict__")
            if "_ostler_read_set" in raw:
                raw["_ostler_read_set"].add(raw["_ostler_param"])
                raw["_ostler_touched"] = True
        return super().__getattribute__(name)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or name in ("given", "fields"):
            raise AttributeError(name)
        fields = object.__getattribute__(self, "fields")
        if name not in fields:
            raise ValueError(f"'{self}' has no {name}")
        raw = object.__getattribute__(self, "__dict__")
        if "_ostler_read_set" in raw:
            raw["_ostler_read_set"].add(raw["_ostler_param"])
            raw["_ostler_touched"] = True
        return fields[name]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Outcome) and str(self) == str(other)

    def __hash__(self) -> int:
        return hash(str(self))

    def __str__(self) -> str:
        rest = told(self.fields)
        return " ".join(part for part in (self.verb, ", ".join(said(each) for each in self.given), f"({rest})" if rest else "") if part)


def _declared_field_names(cls: type) -> tuple[str, ...]:
    names: list[str] = []
    for base in reversed(cls.__mro__):
        if base in (object, Outcome, Gives, Answer):
            continue
        for fname, ann in base.__dict__.get("__annotations__", {}).items():
            if fname.startswith("_") or "ClassVar" in str(ann):
                continue
            if fname not in names:
                names.append(fname)
    return tuple(names)


@dataclass_transform(frozen_default=True)
class Answer(Outcome):
    """What a caller gets back. Subclass with `code=` for statically typed, F12-navigable answers."""

    _answer_code: ClassVar[int | str | None] = None
    _answer_shape: ClassVar[Any] = None
    _answer_name: ClassVar[str | None] = None
    _answer_stays_open: ClassVar[bool] = False
    _typed_fields: ClassVar[tuple[str, ...]] = ()

    def __init_subclass__(
        cls,
        *,
        code: int | str | None = None,
        shape: Any = None,
        name: str | None = None,
        stays_open: bool = False,
        **rest: Any,
    ) -> None:
        super().__init_subclass__(**rest)
        if code is not None:
            cls._answer_code = code
        if shape is not None:
            cls._answer_shape = shape
        cls._answer_name = name or cls.__name__
        cls._answer_stays_open = stays_open
        cls._typed_fields = _declared_field_names(cls)
        cls.__match_args__ = cls._typed_fields

    def __init__(
        self,
        *args: Any,
        name: str | None = None,
        when: Mapping[str, Any] | None = None,
        refuses: Any = None,
        files: Mapping[str, Any] | None = None,
        stays_open: bool | None = None,
        headers: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        **fields: Any,
    ) -> None:
        cls = type(self)
        code_val = cls._answer_code
        if cls is not Answer and code_val is not None:
            bound = dict(zip(cls._typed_fields, args, strict=False))
            for fname in cls._typed_fields:
                if fname in fields:
                    bound[fname] = fields.pop(fname)
                elif fname not in bound and fname in cls.__dict__:
                    bound[fname] = cls.__dict__[fname]
            bound.update(fields)
            shape_val = cls._answer_shape
            if shape_val is None and cls._typed_fields == ("message",) and isinstance(bound.get("message"), str):
                shape_val = bound.pop("message")
            open_flag = cls._answer_stays_open if stays_open is None else stays_open
            case_name = name or cls._answer_name
            runs = ("keeps running",) if open_flag else ()
            super().__init__(code_val, *(() if shape_val is None else (shape_val,)), *runs, **bound)
            self.code, self.shape, self.case_name, self.when = code_val, shape_val, case_name, dict(when or {})
            self.refuses, self.files, self.stays_open = refuses, dict(files or {}), open_flag
            self.beside = {k.lower(): value for k, value in {**(headers or {}), **(metadata or {})}.items()}
            own = set(vars(self))
            for k, v in bound.items():
                if k not in own:
                    object.__setattr__(self, k, v)
            return
        code_arg = args[0]
        shape_arg = args[1] if len(args) > 1 else None
        open_flag = bool(stays_open)
        runs = ("keeps running",) if open_flag else ()
        super().__init__(code_arg, *(() if shape_arg is None else (shape_arg,)), *runs, **fields)
        self.code, self.shape, self.case_name, self.when = code_arg, shape_arg, name, dict(when or {})
        self.refuses, self.files, self.stays_open = refuses, dict(files or {}), open_flag
        self.beside = {k.lower(): value for k, value in {**(headers or {}), **(metadata or {})}.items()}

    def __str__(self) -> str:
        base = super().__str__()
        if self.case_name and str(self.case_name) != str(self.code):
            return f"{base} [{self.case_name}]"
        return base


class File:
    """The name a saved file goes by, and texts that stand in it, both with blanks as in a part's name."""

    def __init__(self, called: str, *, holds: Sequence[str] = ()) -> None:
        self.called = called
        self.holds = (holds,) if isinstance(holds, str) else tuple(holds)

    def __str__(self) -> str:
        return f'"{self.called}"' + (f" holding {', '.join(f'"{each}"' for each in self.holds)}" if self.holds else "")


class Shows(Outcome):
    """The parts of a screen a person then sees."""

    verb = "shows"

    def __init__(
        self, *given: Any, hides: Sequence[Any] = (), focus: Any = None, checked: Any = None, disabled: Any = None,
        expanded: Any = None, selected: Any = None, pressed: Any = None, invalid: Any = None, busy: Any = None,
        saves: str | File | None = None, copied: str | None = None, opens: str | None = None, window_title: str | None = None,
        layout: Sequence[Place] = (), heard: Any = (), **fields: Any,
    ) -> None:
        super().__init__(*given, **fields)
        self.saves = File(saves) if isinstance(saves, str) else saves
        self.copied, self.opens, self.window_title = copied, opens, window_title
        self.hides, self.layout = tuple(hides), tuple(layout)
        self.heard = tuple(heard) if isinstance(heard, (tuple, list)) else (heard,)
        claimed = {"focus": focus, "checked": checked, "disabled": disabled, "expanded": expanded,
                   "selected": selected, "pressed": pressed, "invalid": invalid, "busy": busy}
        self.claims = {word: tuple(each) if isinstance(each, (tuple, list)) else (each,)
                       for word, each in claimed.items() if each is not None}

    def __str__(self) -> str:
        claims = "".join(f"; {word} {', '.join(said(each) for each in parts) or 'nothing'}" for word, parts in self.claims.items())
        kept = f"; saves {self.saves}" if self.saves else ""
        if self.copied is not None:
            kept += f'; copies "{self.copied}"'
        if self.opens is not None:
            kept += f'; opens "{self.opens}"'
        if self.window_title is not None:
            kept += f'; is titled "{self.window_title}"'
        if self.heard:
            kept += f"; heard again {', '.join(said(each) for each in self.heard)}"
        hidden = f"; hides {', '.join(said(each) for each in self.hides)}" if self.hides else ""
        return super().__str__() + hidden + claims + kept + "".join(f"; {str(each).removeprefix('shows ')}" for each in self.layout)


class GoesTo(Outcome):
    """Another screen opens."""

    verb = "goes to"


@dataclass_transform(frozen_default=True)
class Gives(Outcome):
    """What an action hands up to what asked for it. Subclass for statically typed, F12-navigable outcomes."""

    _typed_fields: ClassVar[tuple[str, ...]] = ()

    def __init_subclass__(cls, **rest: Any) -> None:
        super().__init_subclass__(**rest)
        cls._typed_fields = _declared_field_names(cls)
        cls.__match_args__ = cls._typed_fields

    def __init__(self, *args: Any, **fields: Any) -> None:
        if type(self) is not Gives:
            cls = type(self)
            bound = dict(zip(cls._typed_fields, args, strict=False))
            for fname in cls._typed_fields:
                if fname in fields:
                    bound[fname] = fields.pop(fname)
                elif fname not in bound and fname in cls.__dict__:
                    bound[fname] = cls.__dict__[fname]
            bound.update(fields)
            super().__init__(cls.__name__, **bound)
            self.called = cls.__name__
            for k, v in bound.items():
                object.__setattr__(self, k, v)
            return
        raw_name = args[0]
        if hasattr(raw_name, "_read_set") and hasattr(raw_name, "_param"):
            raw_name._read_set.add(raw_name._param)
        name = raw_name.name if hasattr(raw_name, "group") and hasattr(raw_name, "name") else raw_name
        super().__init__(name, **fields)
        self.called = name


class Logs(Outcome):
    """A line in the log of the program."""

    verb = "logs"


class Writes(Outcome):
    """Something a state holds moves to another of the states it permits."""

    verb = "writes"

    def __init__(self, state: Any, now: str) -> None:
        super().__init__(state, now)
        self.state, self.now = state, now


class Sends(Outcome):
    """A message or a call leaves for another element."""

    verb = "sends"


class Nothing(Outcome):
    """Nothing changes and nobody is told, with why."""

    verb = "does nothing:"


class Impossible(Outcome):
    """These values never meet, with why."""

    verb = "impossible:"
