from __future__ import annotations

import dis
from types import ModuleType

from ostler.layered.grammar import Refused, word
from ostler.layered.values import Field, Record

TOOLS = (
    "re",
    "math",
    "struct",
    "json",
    "base64",
    "hashlib",
    "datetime",
    "decimal",
    "zoneinfo",
    "unicodedata",
    "urllib.parse",
)


def plain(f):
    """A rule uses only the values it is given and the few tools whose meaning the reference states."""
    for instruction in dis.get_instructions(f):
        loads_global = instruction.opname in ("LOAD_GLOBAL", "LOAD_NAME")
        value = f.__globals__.get(instruction.argval) if loads_global else None
        takes_outside_input(f, instruction, value)
        uses_other_library(f, instruction, value)


def takes_outside_input(f, instruction, value):
    """Refuses a builtin or a clock whose answer is not in the rule's inputs."""
    if (
        instruction.opname == "LOAD_GLOBAL"
        and instruction.argval in ("open", "input", "hash", "id", "eval", "exec", "print")
        and (value is None)
        or (instruction.opname in ("LOAD_ATTR", "LOAD_METHOD") and instruction.argval in ("now", "today", "utcnow"))
    ):
        raise Refused(
            f"{f.__name__} uses {instruction.argval}, whose answer is not in its inputs. Hand the value to the rule"
        )


def uses_other_library(f, instruction, value):
    if type(value) is ModuleType and value.__name__ not in TOOLS:
        refuse_library(f, value.__name__)
    if instruction.opname == "IMPORT_NAME" and instruction.argval not in TOOLS:
        refuse_library(f, instruction.argval)


def refuse_library(f, library):
    raise Refused(
        f"{f.__name__} uses {library}, a library with choices of its own. A rule may use: {', '.join(TOOLS)}. Give the library an Engine, or a Place on library"
    )


def handed(f, a):
    """The inputs of an example. A record given as its values in order is made a record again."""
    kinds = [f.__annotations__.get(n) for n in f.__code__.co_varnames[: f.__code__.co_argcount]]
    return tuple((remade(kinds[i] if i < len(kinds) else None, value) for i, value in enumerate(a)))


def remade(kind, value):
    """A value of an example, as the record or list of records its kind says."""
    if isinstance(value, Record) or not isinstance(value, (tuple, list)):
        return value
    if isinstance(kind, Field) and kind.of and isinstance(kind.of[0], list) and isinstance(kind.of[0][0], type):
        return type(value)((remade(kind.of[0][0], item) for item in value))
    if not (isinstance(kind, type) and issubclass(kind, Record)):
        return value
    names = [name for name, field in vars(kind).items() if isinstance(field, Field)]
    return kind(**dict(zip(names, value))) if len(names) == len(value) else value


def is_error_type(value) -> bool:
    return isinstance(value, type) and issubclass(value, BaseException)


def declared_raises(f) -> tuple[type[BaseException], ...]:
    return tuple(want for _, want in getattr(f, "examples", ()) if is_error_type(want))


@word(
    "core",
    "A decision over values, as a function whose examples are run. Each example is ((inputs), result), or ((inputs), ErrorType) when the rule raises that error. A rule on an event gets each event fact and each input of the core under its own name. Any other name is refused.",
    exact="files of more examples",
)
def rule(*examples, exact=None):
    """A function with its examples, each ((inputs), result) or ((inputs), ErrorType). `exact` names files of more examples."""

    def decorate(f):
        plain(f)
        f.__globals__.setdefault(f.__name__, f)
        for given, want in examples:
            if is_error_type(want):
                try:
                    got = f(*handed(f, given))
                except want:
                    continue
                except BaseException as bad:
                    raise Refused(
                        f"{f.__name__}{given} raises {type(bad).__name__}, the example says {want.__name__}"
                    ) from bad
                raise Refused(
                    f"{f.__name__}{given} gives {got!r}, the example says it raises {want.__name__}"
                )
            got = f(*handed(f, given))
            if got != want:
                raise Refused(f"{f.__name__}{given} gives {got!r}, the example says {want!r}")
        if not examples and (not exact):
            raise Refused(f"{f.__name__} has no example")
        f.examples = examples
        return f

    return decorate
