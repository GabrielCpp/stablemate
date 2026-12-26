"""What an end of the book shows, worked out from the values it ended with."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import quote, urlencode

from ostler import words
from ostler.layered.links import fname, root
from ostler.layered.play.draws import ANYTHING, Unsaid
from ostler.layered.play.companies import Reply
from ostler.layered.play.memory import Memory

BLANK = re.compile(r"{([\w.]+)}")


@dataclass
class Told:
    """Everything a Shows may read: the ends that were reached, the inputs, and the item of a list."""

    ends: list[Any]
    given: dict[str, Any]
    memory: Memory
    item: Any = None
    free: frozenset[str] = frozenset()
    fresh: dict[words.Field, Any] = field(default_factory=dict)

    def of(self, item: Any) -> "Told":
        return replace(self, item=item)

    def field(self, wanted: words.Field) -> Any:
        if self.item is not None and holds(self.item, wanted):
            return part(self.item, wanted)
        for end in self.ends:
            for name, declared in facts(type(end)).items():
                if declared is wanted or (isinstance(declared, words.Field) and root(declared) is root(wanted)):
                    return getattr(end, name)
        for end in self.ends:
            for name, declared in facts(type(end)).items():
                if declared is wanted.__dict__.get("owner"):
                    return part(getattr(end, name), wanted)
        if root(wanted).k.get("drawn"):
            return self.drawn(root(wanted))
        raise Unsaid(f"{fname(wanted)}, which no end holds")

    def drawn(self, wanted: words.Field) -> Any:
        """A value the app draws for this answer alone, the same wherever the answer shows it."""
        if wanted not in self.fresh:
            self.fresh[wanted] = self.memory.draws.draw(wanted)
        return self.fresh[wanted]

    def has_rows(self, holds_record: Any) -> bool:
        for end in self.ends:
            for declared in facts(type(end)).values():
                kind = root(declared).of[0] if isinstance(declared, words.Field) and root(declared).of else declared
                if isinstance(kind, list) and kind[0] is holds_record:
                    return True
        return False

    def rows(self, holds_record: Any) -> list[Any]:
        for end in self.ends:
            for name, declared in facts(type(end)).items():
                kind = root(declared).of[0] if isinstance(declared, words.Field) and root(declared).of else declared
                if isinstance(kind, list) and kind[0] is holds_record:
                    return listed(getattr(end, name))
        raise Unsaid(f"a list of {holds_record.__name__}, which no end holds")

    def name(self, path: str) -> Any:
        first, *rest = path.split(".")
        value: Any = None
        for source in (self.item, *self.ends):
            if source is not None and first in named(source):
                value = getattr(source, first)
                break
            if worked_out(source, first):
                value = made(source, first)
                break
        else:
            if first not in self.given:
                raise Unsaid(f"{{{path}}}, which nothing holds")
            value = self.given[first]
        for each in rest:
            value = made(value, each) if worked_out(value, each) else getattr(value, each)
        return value


def freed(element: Any) -> frozenset[str]:
    """The names an entry or a place lets differ."""
    return frozenset(getattr(element, "free", None) or ())


def facts(end: type) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in reversed(end.__mro__):
        out.update({name: value for name, value in vars(kind).items() if name[0] != "_" and not callable(value)
                    or isinstance(value, type)})
    return out


def named(source: Any) -> dict[str, Any]:
    return source.values if isinstance(source, Reply) else getattr(source, "__dict__", {})


def listed(rows: Any) -> list[Any]:
    return list(rows.rows if isinstance(rows, Reply) else rows)


def holds(item: Any, wanted: words.Field) -> bool:
    if worked_out(item, root(wanted).__dict__.get("name", "")):
        return declared_on(item, root(wanted).__dict__["name"]) is root(wanted)
    if isinstance(item, Reply):
        return any(root(field) is root(wanted) for field, _ in item.fields)
    return isinstance(item, words.Record) and wanted.__dict__.get("name") in vars(item)


def part(item: Any, wanted: words.Field) -> Any:
    if worked_out(item, root(wanted).__dict__.get("name", "")):
        return made(item, root(wanted).__dict__["name"])
    if isinstance(item, Reply):
        return item.field(wanted)
    return getattr(item, wanted.__dict__["name"])


def worked_out(item: Any, name: str) -> bool:
    """Whether a name is a field that a rule makes from the other fields of the same record."""
    return "by" in getattr(declared_on(item, name), "k", {})


def declared_on(item: Any, name: str) -> Any:
    owners = [root(field).__dict__.get("owner") for field, _ in item.fields] if isinstance(item, Reply) else [type(item)]
    return next((vars(owner)[name] for owner in owners if owner and isinstance(vars(owner).get(name), words.Field)), None)


def made(item: Any, name: str) -> Any:
    """What the rule makes, from the fields that its inputs name."""
    rule = declared_on(item, name).k["by"]
    given = rule.__code__.co_varnames[: rule.__code__.co_argcount]
    return rule(*(made(item, each) if worked_out(item, each) else part(item, declared_on(item, each)) for each in given))


def filled(text: str, told: Told) -> str:
    return BLANK.sub(lambda found: ANYTHING if told.free & {found[1], *found[1].split(".")} else as_text(told.name(found[1])), text)


def as_text(value: Any) -> str:
    return "" if value is None else str(value)


def record_of(shape: dict[str, Any], told: Told | None = None) -> Any:
    owners = {value.__dict__.get("owner") for value in shape.values() if isinstance(value, words.Field)}
    if len(owners) == 1:
        return owners.pop()
    if told is not None and len(owners) > 1:
        held = [owner for owner in owners if owner is not None and told.has_rows(owner)]
        if len(held) == 1:
            return held[0]
    raise Unsaid("a list whose items mix records")


def told_as(shape: Any, told: Told) -> Any:
    """A value of a Shows with its fields filled in, in the form JSON gives it."""
    if isinstance(shape, type) and issubclass(shape, words.Record):
        source = told.item
        if source is None:
            source = next((getattr(end, name) for end in told.ends for name, declared in facts(type(end)).items()
                           if declared is shape), None)
        if source is None:
            raise Unsaid(f"{shape.__name__}, which no end holds")
        return {name: ANYTHING if name in told.free else as_json(part(source, field), told.free) if holds(source, field)
                else field.k.get("starts") for name, field in vars(shape).items() if isinstance(field, words.Field)}
    if isinstance(shape, words.Field):
        return ANYTHING if fname(shape).split(".")[-1] in told.free else as_json(told.field(shape), told.free)
    if isinstance(shape, words.Exact):
        return filled(shape.of[0], told)
    if isinstance(shape, words.Leads):
        return address_of(shape, told)
    if isinstance(shape, dict):
        return {name: ANYTHING if name in told.free else told_as(value, told) for name, value in shape.items()}
    if isinstance(shape, list) and len(shape) == 1:
        record = record_of(shape[0], told) if isinstance(shape[0], dict) else shape[0]
        return [told_as(shape[0], told.of(row)) for row in told.rows(record)]
    if isinstance(shape, (tuple, list)):
        return [told_as(value, told) for value in shape]
    if shape is None or isinstance(shape, (str, int, float)):
        return shape
    raise Unsaid(f"a body that holds {shape!r}")


def as_json(value: Any, free: frozenset[str] = frozenset()) -> Any:
    if isinstance(value, words.Record):
        return {name: ANYTHING if name in free else as_json(getattr(value, name), free) for name, field in vars(type(value)).items()
                if isinstance(field, words.Field)}
    if isinstance(value, Reply):
        return as_json(value.rows, free) if value.rows else as_json(value.values, free)
    if isinstance(value, dict):
        return {name: ANYTHING if name in free else as_json(each, free) for name, each in value.items()}
    return [as_json(each, free) for each in value] if isinstance(value, (list, tuple)) else value


def address_of(leads: words.Leads, told: Told) -> str:
    to, with_ = leads.of[0], leads.k.get("with_") or {}
    given = {name: as_text(told_as(value, told)) for name, value in with_.items()}
    if isinstance(to, type) and issubclass(to, words.Place):
        path = leads.k.get("path", "")
        query = {name: as_text(told_as(value, told)) for name, value in (leads.k.get("query") or {}).items()}
        return setting_of(to.at.of[1], told) + filled(path, told) + (f"?{urlencode(query)}" if query else "")
    address = to if isinstance(to, str) else to.address
    path = address.partition(" ")[2] or address
    query = {name: as_text(told_as(value, told)) for name, value in (leads.k.get("query") or {}).items()}
    path = BLANK.sub(lambda found: quote(given[found[1]], safe=""), path)
    return path + (f"?{urlencode(query)}" if query else "")


def setting_of(where: Any, told: Told) -> str:
    return where if isinstance(where, str) else str(told.memory.setting(where))
