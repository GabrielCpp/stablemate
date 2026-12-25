from __future__ import annotations

from typing import Any

from ostler.layered.grammar import Refused, Said, near, word
from ostler.layered.surfaces import DRIVES, HELD_IN, STANDS, store
from ostler.layered.values import Setting


@word(
    "out",
    "Where something is kept, or a thing outside that the app drives. Set `at`; `copy_of`, `read_by`, `kept_for`, `refreshed` when it is a copy. `sample` is a real file or answer, which gives the shape and the type of all it holds. `others` says whether what it does not name is `kept` or `dropped` on a write. `signed_by` is a Signed, or 'nobody'. A path goes down one name at each dot, `0` is the first item of a list, and `*` is every item. The keys of a move's `takes` read the same way. `absent` says whether a write to one that is not there makes it (`made`, with its folders) or is `skipped`. `damaged` says whether a write over one it cannot read is done (`replaced`) or not (`left`, which answers `damaged`, refused). A read of a list with one it cannot read answers `damaged` for the whole list, unless `damaged` is `skipped`, which passes over that one. Left out, `others` is `kept`, `damaged` is `left`, and a file's `absent` is `made`. For a row the move decides. Reading or lending one that is not there gives the answer `nothing`. `None` stands for an answer nobody knows, and `nothing` for a thing that is not there. `free` works as on an Entry. The `at` of a place on `call` is the first part of the address, a Setting, and the `path` of a move comes after it. `sends` is each request a company sends this app: {a name: (the address of the entry, seen or assumed with a capture of the whole request)}.",
)
class Place:
    copy_of = read_by = signed_by = absent = damaged = sends = None
    at: Any

    def __init_subclass__(cls):
        if cls.at and cls.at.surface is store:
            if vars(cls).get("sample"):
                raise Refused(
                    f"{cls.__name__} has a sample of its rows. A book never says how the app keeps its data. The Field of each value gives its form"
                )
            for name, value in vars(cls).items():
                if isinstance(value, Keeps) and (len(value.of) > 1 or "old" in value.k):
                    raise Refused(
                        f"{cls.__name__}.{name} says how it is stored. In a store write Keeps(Record.field) alone"
                    )
        for attribute, allowed in (("absent", ("made", "skipped")), ("damaged", ("replaced", "left", "skipped"))):
            if vars(cls).get(attribute) not in (None, *allowed):
                near(f"{cls.__name__}.{attribute} = {vars(cls)[attribute]!r}", allowed)


@word(
    "out",
    "Where one field stands in a place: a name, a path of names with dots, 'one line each' or 'whole file'.",
    written="a rule from the value to what is stored, or two rules, the second for the way back",
    lost="what the way there and back drops, each with its reason",
    locked="what the page lets nobody edit, because the way back cannot hold it",
    unique="the place refuses a second row with the same value",
    longest="most characters the place holds",
    on_write="what the place changes by itself",
    old="shapes written before, with the rule that brings each to today's",
)
class Keeps(Said):
    pass


EACH = ("each browser", "each device")


@word(
    "out",
    "Where a place is. `At(store)` is all the app remembers by itself, and names no table, column or path, because each app built from the book chooses them. `At(store, product='Acme Identity', shared_with='the web app')` is one that another app uses too, so a builder keeps that product and its form. `At(store, 'each browser')` and `At(store, 'each device')` are one for each of these. A {blank} in its name makes one place for each value, and the move fills it from its `takes`.",
    facts="facts of its surface. In a file's path, `~` is the home folder of the person who runs the app",
)
class At(Said):
    def __init__(self, surface, name=None, /, **facts):
        if surface is store and name not in (None, *EACH):
            raise Refused(
                f"At(store, {name!r}) says where the app keeps its data, and a book never does. Write At(store), or say whose it is with {' or '.join(map(repr, EACH))}"
            )
        if surface is not store and name is None:
            raise Refused(f"At({surface.name}) names no place")
        if surface.name == "call" and (not isinstance(name, Setting)):
            raise Refused(
                f"At(call, {name!r}) fixes an address. Write a Setting, and put an address that is the same everywhere in its starts"
            )
        if surface is store and ("product" in facts) != ("shared_with" in facts):
            raise Refused("At(store) names its product only when another app or person uses the same one. Say both product= and shared_with=")
        if surface.name in ("call", "cloud") and "product" not in facts:
            raise Refused(f"At({surface.name}) does not say whose product answers. Add product=")
        known = {**surface.shows, **DRIVES, **HELD_IN, **STANDS.get(surface.name, {})}
        for fact in facts:
            if fact.replace("_", " ") not in known:
                near(f"At({surface.name}, {fact}=)", known)
        self.of, self.k, self.surface = ((surface, name), facts, surface)
