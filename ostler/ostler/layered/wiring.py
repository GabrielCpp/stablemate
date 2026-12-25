from __future__ import annotations

from ostler.layered.cores import Core
from ostler.layered.entries import Around, From, many
from ostler.layered.grammar import Refused


def sub_of(ns, base):
    """The classes of the book that extend a word, in the order they were met."""
    return [
        v
        for v in dict.fromkeys((x for x in ns.values() if isinstance(x, type)))
        if issubclass(v, base) and v is not base and not v.__module__.startswith("ostler.")
    ]


def covers(a, e):
    """Whether an Around applies to an entry."""
    if a.on not in (None, e.on):
        return False
    if isinstance(a.entries, tuple):
        return e in a.entries
    address = getattr(e, "written", e.address)
    return a.entries == "all" or (isinstance(address, str) and any(word.startswith(a.entries) for word in address.split()))


def shared(ns, e, name):
    """What an entry says of one thing many share, or else the first of what surrounds it that does."""
    for element in (e, *(around for around in sub_of(ns, Around) if covers(around, e))):
        if getattr(element, name, None) is not None:
            return getattr(element, name)
    return None


def takes_from(ns, e, place):
    """The names an entry takes from one place, with what surrounds it."""
    taken = [e.takes, *(around.takes for around in sub_of(ns, Around) if covers(around, e))]
    return [name for takes in taken for name, value in takes.items() if isinstance(value, From) and value.of[0] == place]


def options(ns, e):
    """The names an entry on a command takes that the caller types as options."""
    words = (e.address or "").split()
    return [name for name in takes_from(ns, e, "argument") if e.takes.get(name) is None or e.takes[name].k.get("name", name) not in words]


def gates(ns, e):
    """The cores that run before an entry, each with the result that lets the caller through."""
    own = getattr(e, "open_to", None)
    out = []
    if own is None:
        own = tuple(
            (result for around in sub_of(ns, Around) if covers(around, e) for result in many(getattr(around, "open_to", None)))
        )
    for result in many(own):
        if result == "everyone":
            continue
        by = [core for core in sub_of(ns, Core) if result in core.results]
        if len(by) != 1:
            raise Refused(f"{e.__name__} is open to {result.__name__}, and {len(by)} cores end in it. Exactly one must")
        out.append((by[0], result))
    return out
