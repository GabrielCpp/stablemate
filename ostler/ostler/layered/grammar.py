from __future__ import annotations

import re
from typing import Any


class Refused(Exception):
    pass


WORDS = {}


def word(group, means, **args):

    def register(cls):
        cls.ARGS, cls.MEANS, cls.GROUP = (args, means, group)
        WORDS[cls.__name__] = cls
        return cls

    return register


def near(name, known):
    raise Refused(f"{name!r} is not a word here. Known: {', '.join(sorted(known)) or 'none'}")


def told(where, v):
    """A sentence is no value. Words the app shows are Exact("..."), all else is a rule, a field or a listed choice."""
    if (
        isinstance(v, str)
        and len(v.split()) > 3
        and (not re.match("[\\d.]+ ", v))
        and (not v.startswith(("/", "http")))
    ):
        raise Refused(
            f"{where}: {v[:60]!r} is a sentence. Give Exact(...) when the app shows it, else a rule, a field or a choice"
        )
    if isinstance(v, (dict, list, tuple)):
        for item in v.values() if isinstance(v, dict) else v:
            told(where, item)


RULES = ("when", "only_if", "off", "check", "checks", "through", "marks", "written", "pasted", "keys")


class Said:
    """A word used as a call: Word(positional..., argument=value)."""

    ARGS = {}
    of: tuple[Any, ...]
    k: dict[str, Any]

    def __init__(self, *of, **facts):
        for arg, value in facts.items():
            if arg not in self.ARGS:
                near(f"{type(self).__name__}({arg}=)", self.ARGS)
            told(f"{type(self).__name__}({arg}=)", value)
            if arg in RULES and isinstance(value, str):
                raise Refused(f"{type(self).__name__}({arg}=) takes a condition or a rule, not {value[:40]!r}")
        self.of, self.k = (of, facts)

    def is_(self, o):
        return Reading(self, "is", o)

    def __format__(self, f):
        raise Refused(f"{type(self).__name__} stands inside a text. Pass it as a value")

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        if n in self.k:
            return self.k[n]
        if n in getattr(type(self), "READS", ()):
            return Reading(self, n)
        near(f"{type(self).__name__}.{n}", getattr(type(self), "READS", ()))

    def __lt__(self, other):
        return Reading(self, "<", other)

    def __le__(self, other):
        return Reading(self, "<=", other)

    def __gt__(self, other):
        return Reading(self, ">", other)

    def __ge__(self, other):
        return Reading(self, ">=", other)


class Reading:
    """A value read from something: page.visible, held > 3, ticket.gives(NoTicket)."""

    def __init__(self, of, name, *a):
        self.of, self.name, self.a = (of, name, a)

    def _compared(self, op, other):
        return Reading(self, op, other)

    def __lt__(self, other):
        return self._compared("<", other)

    def __le__(self, other):
        return self._compared("<=", other)

    def __gt__(self, other):
        return self._compared(">", other)

    def __ge__(self, other):
        return self._compared(">=", other)

    def __and__(self, other):
        return self._compared("and", other)

    def __or__(self, other):
        return self._compared("or", other)

    def __invert__(self):
        return Reading(self, "not")

    def is_(self, o):
        return self._compared("is", o)

    def over(self, t):
        return self._compared("over", span(t))

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        if self.name == "result":
            core = self.of.of[0]
            had = [r for r in getattr(core, "results", ()) if n in vars(r)]
            if had:
                return Reading(self, n)
        raise Refused(
            f"Nothing stands behind .{self.name}, so .{n} cannot be read. Ask how a core ended with run.gives(Found), and compare a field of its Result as in Found.count > 2"
        )

    def __repr__(self):
        return f"a condition on {self.name}"

    def __format__(self, f):
        raise Refused(f"{self.name} stands inside a text. Pass it as a value")


def span(t):
    if not re.fullmatch("[\\d.]+ (ms|seconds?|minutes?|hours?|days?|frames?)|[\\d.]+ per second|no limit", str(t)):
        raise Refused(f"{t!r} is not a time such as '5 seconds'")
    return t
