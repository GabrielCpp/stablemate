from __future__ import annotations

from ostler.layered.cores import Core
from ostler.layered.entries import Around, many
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
    return a.entries == "all" or (
        e in a.entries if isinstance(a.entries, tuple) else str(a.entries) in (e.address or "")
    )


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
