"""What a request of a surface carries: the fields, settings and words its book gives, whichever form it is written in."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ostler.servicebook import words
from ostler.servicebook.states import MISSING, Carries, Condition, From, Group, OneOf, Option, Setting, Text, Typed, Whole, declared

if TYPE_CHECKING:
    from ostler.servicebook.loading import Library


def layered(of: Any) -> bool:
    """Whether an element says what comes out of it with `result`."""
    return getattr(of, "result", None) is not None


def unshown(of: Any) -> list[From]:
    """The calls an element makes and shows no answer of: a `From` among its `reads`."""
    return [each for each in getattr(of, "reads", ()) if isinstance(each, From)]


def named(library: Library, of: Any) -> list[Any]:
    """The operations an element says it makes or sends, each written as a `Call` or as the operation itself."""
    said = (*getattr(of, "calls", ()), *getattr(of, "reads", ()), getattr(of, "sends", None) if isinstance(of, type) and issubclass(of, words.Interaction) else None)
    return [library.asked(each) if isinstance(each, words.Call) else library.find(each) for each in said if isinstance(each, (words.Call, type))]


def taken(of: Any) -> dict[str, Any]:
    """Each thing a caller gives a surface, by the name a journey gives it with."""
    given = {name.lstrip("-"): each for name, each in (getattr(of, "takes", {}) or {}).items()}
    return given | {each.typed.lstrip("-"): each for each in declared(of).values() if isinstance(each, Typed)}


def beside(of: Any) -> dict[str, Any]:
    """What travels beside the main part of a request: the headers of an endpoint, the metadata of a remote call."""
    return dict(getattr(of, "headers", None) or getattr(of, "metadata", None) or {})


def proof_key(of: Any) -> str:
    """The header or metadata key that carries the actor's proof of who it is."""
    named = next((name for name in beside(of) if name.lower() == "authorization"), None)
    return named or ("authorization" if issubclass(of, words.Rpc) else "Authorization")


def given(of: Any) -> dict[str, Any]:
    """Each thing a caller gives, in the main part or beside it, apart from the proof of who it is."""
    return taken(of) | {name: each for name, each in beside(of).items() if name != proof_key(of)}


def told_of(of: Any) -> type[words.Record] | None:
    """The record a message carries."""
    return next((each.of for each in taken(of).values() if carries(each)), None) if issubclass(of, words.Heard) else None


def carries(each: Any) -> bool:
    return isinstance(each, OneOf) and isinstance(each.of, type) and issubclass(each.of, words.Record)


def fields(of: Any) -> dict[str, words.Field]:
    if not layered(of):
        return dict(of.fields())
    record = told_of(of)
    own = {name: each for name, each in record.fields().items() if not isinstance(each, words.Opaque)} if record else {}
    sent = {name: each for name, each in given(of).items() if isinstance(each, (words.Field, Group))
            and not isinstance(each, Setting) and not carries(each)}
    return own | {name: each if isinstance(each, words.Field) else field_of(each, name) for name, each in sent.items()}


def described(name: str) -> bool:
    """Whether a value is told in words, such as `not an address`, and is no value a caller could send."""
    return " " in name


def left_out(of: Any, sends: Mapping[str, Any]) -> list[str]:
    """What a caller usually gives, that the book only tells in words and this request leaves out."""
    if not layered(of):
        return []
    return [name for name, each in given(of).items() if name not in sends and isinstance(each, Group) and not carries(each)
            and getattr(each, "default", None) is None and described(each.names[0])]


def field_of(group: Group, name: str = "") -> words.Field:
    """A field whose sample is the normal value of a group."""
    inner = group.inner if isinstance(group, Typed) else group
    usual = next(iter(inner.bindings.values())) if isinstance(inner, Condition) else None
    if isinstance(usual, Carries) and name in usual.sends:
        value = usual.sends[name]
        if usual.fields():
            return words.Field(type(value), required=False)
        return words.Field(type(value), example=value, required=value is not None)
    required = getattr(group, "default", None) is None and group.names[0] != MISSING and not described(group.names[0])
    if isinstance(inner, Whole):
        return words.Field(int, least=inner.least, most=inner.most, required=required)
    if isinstance(inner, Text):
        return words.Field(str, least=1, most=inner.longest, required=required)
    return words.Field(str, one_of=tuple(each for each in inner.names if not described(each)) if isinstance(inner, OneOf) else (), required=required)


def settings(of: Any) -> dict[str, words.Field]:
    if not isinstance(of, type) or not issubclass(of, words.Command):
        return {}
    written = dict(of.settings)
    if not layered(of):
        return written
    given = taken(of)
    signs = {name: words.Field(each, required=False) for name, each in given.items() if isinstance(each, words.Actor)}
    return written | signs | {name: words.Field(each.of if isinstance(each.of, words.Actor) else str, required=each.default is None)
                              for name, each in given.items() if isinstance(each, Setting)}


def typed(of: Any) -> str:
    """The line a person types, with a place for each thing it takes."""
    if not layered(of):
        return str(of.words)
    options = [name for name in getattr(of, "takes", {}) or {} if name.startswith("-")]
    options += [each.typed for each in declared(of).values() if isinstance(each, Option)]
    bare = [name for name, each in (getattr(of, "takes", {}) or {}).items() if not name.startswith("-") and not isinstance(each, words.Actor)]
    return " ".join([of.typed, *(f"{name} {{{name.lstrip('-')}}}" for name in options), *(f"{{{name}}}" for name in bare)])


def as_asker(of: Any, group: Condition, account: Any) -> str:
    """The value a condition has for whoever asks. Whoever the element admits meets the usual one. Somebody barred meets the
    one that names them, or else the one that names somebody barred who signs in the same way. Whoever signs in only as the
    admitted do meets the usual one. Anybody else a call or a page signs in counts as barred, and never as a forger."""
    asker, role = getattr(account, "actor", account), getattr(of, "role", None)
    admitted = role if isinstance(role, tuple) else (role,)
    bound = {name: each for name, each in group.bindings.items() if isinstance(each, words.Actor)}
    if asker is None or role is None or asker in admitted:
        return group.names[0]
    own = next((name for name, each in bound.items() if each is asker), None)
    if own is not None or not any(each in admitted for each in bound.values()):
        return own or group.names[0]
    barred = {name: each for name, each in bound.items() if each not in admitted}
    alike = next((name for name, each in barred.items() if each.signs_in is asker.signs_in), None)
    if alike is not None or not (asker.signs_in is None or isinstance(asker.signs_in, type)):
        return alike or group.names[0]
    if asker.signs_in is not None and any(each.signs_in is asker.signs_in for each in bound.values()):
        return group.names[0]
    return next((name for name, each in barred.items() if isinstance(each.signs_in, type)), group.names[0])
