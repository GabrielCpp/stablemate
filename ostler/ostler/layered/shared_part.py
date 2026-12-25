"""What a book has to say of the part that every entry shares, and of the app around them. "Not there" is an answer."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered import walking, wiring

ASKED = {
    "under": "what stands before its address, such as '/api', or '' for nothing",
    "other_method": "what its address gives to a method it does not have, or 'anything else'",
    "origins": "what a page of another site gets, or 'not looked at'",
    "body": "how its body is read: missing, unreadable, more text after it, capitals and the longest",
    "again": "which value counts when a name is given twice: 'first', 'last' or a Result",
    "options": "how its options are read: one nobody knows, and `--name=value`",
}
APP = {
    "start": "what the app does and prints when it starts",
    "stop": "what it does with running work when it is told to stop",
    "settings": "which settings it reads",
    "logs": "the lines it prints while it runs",
}


def points(ns: dict[str, Any], entry: Any) -> list[str]:
    """The shared points an entry has to have an answer to."""
    if entry.address == "anything else":
        return ["origins"] if entry.on is words.call else []
    if entry.on is words.call:
        read = {"body": "body", "query": "again"}
        return ["under", "other_method", "origins", *(point for place, point in read.items() if wiring.takes_from(ns, entry, place))]
    return ["again", "options"] if entry.on is words.command and wiring.options(ns, entry) else []


def unsaid_points(ns: dict[str, Any]) -> Iterator[str]:
    """Each shared point nobody answers, once for all the entries that ask it."""
    asked_by: dict[str, list[str]] = {}
    for entry in walking.sub(ns, words.Entry):
        for point in points(ns, entry):
            if wiring.shared(ns, entry, point) is None:
                asked_by.setdefault(point, []).append(entry.__name__)
    for point, names in asked_by.items():
        more = f" and {len(names) - 1} more" if len(names) > 1 else ""
        yield f"nobody says `{point}` for {names[0]}{more}: {ASKED[point]}. Say it once in an Around that covers them"


def misplaced_words(ns: dict[str, Any]) -> Iterator[str]:
    """A shared point answered with something that is no answer to it."""
    kinds = {"body": words.Body, "options": words.Options, "origins": (words.Origins, str), "other_method": (words.Shows, str), "under": str}
    texts = {"origins": "not looked at", "other_method": "anything else"}
    for element in (*walking.sub(ns, words.Entry), *walking.sub(ns, words.Around)):
        for point in ASKED:
            said = getattr(element, point, None) if element.on in (None, words.call, words.command) else None
            if said is None:
                continue
            ended = isinstance(said, type) and issubclass(said, words.Result)
            if point == "other_method" and isinstance(said, tuple) and len(said) == 2:
                said = said[1]
            if point == "again":
                fits = said in ("first", "last") or ended
            else:
                fits = isinstance(said, kinds[point]) and not (isinstance(said, str) and point in texts and said != texts[point])
            if not fits:
                yield f"{element.__name__}.{point} is no answer to: {ASKED[point]}"


def unsaid_app(ns: dict[str, Any]) -> Iterator[str]:
    """The start, the stop, the settings and the log lines that a book passes over."""
    service = walking.sub(ns, words.Service)[0]
    without = service.without
    machine = {entry.address for entry in walking.sub(ns, words.Entry) if entry.on is words.machine}
    said = {
        "start": "starts" in machine,
        "stop": "stops" in machine,
        "settings": any(isinstance(value, words.Setting) for value in ns.values()),
        "logs": any(entry.on is not words.command and printed(entry) for entry in (*walking.sub(ns, words.Entry), *walking.sub(ns, words.Around))),
    }
    for point, about in APP.items():
        if point not in without and not said[point]:
            yield f"nobody says {about}. Write it as an item, or give {service.__name__}.without a reason under {point!r}"
        elif point in without and said[point]:
            yield f"{service.__name__}.without says there is no {point}, and the book states it"
        elif point in without and not (isinstance(without[point], str) and len(without[point].split()) > 2):
            yield f"{service.__name__}.without: nobody says why there is no {point}"
    yield from (f"{service.__name__}.without: {name!r} is none of {', '.join(APP)}" for name in without if name not in APP)


def printed(element: Any) -> list[words.Shows]:
    """The lines an entry that is no command prints beside its answer."""
    told = [*(element.answers or {}).values(), getattr(element, "gives", None), getattr(element, "adds", None)]
    return [each for one in told for each in words.many(one) if isinstance(each, words.Shows) and each.of[0] is words.command]


def unsaid(ns: dict[str, Any]) -> Iterator[str]:
    yield from misplaced_words(ns)
    yield from unsaid_points(ns)
    yield from unsaid_app(ns)
