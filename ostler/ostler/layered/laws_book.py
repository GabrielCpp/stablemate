from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered import walking

SHORT = ("each browser", "each device")
ENDS = re.compile(r"\d+ (second|minute|hour|day)s?|until the server stops")
ADDS = ("add", "add or change")


def linked_places(ns: dict[str, Any]) -> list[tuple[Any, Any]]:
    """Each Place that is linked to, with what the link gives it."""
    moved = [(move.to, move.takes) for move in walking.sub(ns, words.Move) if move.takes]
    led = [
        (x.of[0], x.k)
        for value in list(ns.values())
        for x in walking.walk(value)
        if isinstance(x, (words.Leads, words.Goes))
        and x.of
        and isinstance(x.of[0], type)
        and issubclass(x.of[0], words.Place)
    ]
    return moved + led


def unsent_addresses(ns: dict[str, Any]) -> Iterator[str]:
    """The addresses of this app given to a company that no `sends` names."""
    for place, given in linked_places(ns):
        if place.at.surface is not words.call:
            continue
        for x in walking.walk(given):
            if not isinstance(x, words.Leads) or "base" not in x.k:
                continue
            address = (x.of[0] if isinstance(x.of[0], str) else x.of[0].address).split()[-1]
            if address not in [sent.split()[-1] for sent, _ in (place.sends or {}).values()]:
                yield f"{place.__name__} is given the address {address}, and nobody says what it sends there. Add sends"


def unanswered_sends(ns: dict[str, Any]) -> Iterator[str]:
    """The requests a company sends that no one entry answers."""
    entries = [
        e.address
        for e in walking.sub(ns, words.Entry)
        if e.on in (words.call, words.page) and isinstance(e.address, str)
    ]
    for place in walking.sub(ns, words.Place):
        for name, (address, _) in (place.sends or {}).items():
            there = [e for e in entries if address in (e, e.split()[-1])]
            if not there:
                yield f"{place.__name__}.sends {name!r} goes to {address}, which is no entry of the book"
            elif len(there) > 1:
                yield (
                    f"{place.__name__}.sends {name!r} goes to {address}, and {len(there)} entries have it. "
                    "Write the method too"
                )


def unheard_addresses(ns: dict[str, Any]) -> list[str]:
    return sorted({*unsent_addresses(ns), *unanswered_sends(ns)})


def is_filled_by_start(ns: dict[str, Any], place: Any, at_start: list[Any]) -> bool:
    adders = [
        core
        for core in walking.sub(ns, words.Core)
        if any(move.to is place and move.does in ADDS for move in walking.moves(core, ns))
    ]
    return bool(adders) and all(core in at_start for core in adders)


def needs_rows(place: Any) -> bool:
    """Whether a new copy of the app would miss the rows of this place."""
    if place.at.surface is not words.store or not any(isinstance(v, words.Keeps) for v in vars(place).values()):
        return False
    return not (place.copy_of or place.at.of[1] in SHORT or ENDS.fullmatch(str(place.at.k.get("keeps", ""))))


def empty_stores(ns: dict[str, Any]) -> Iterator[str]:
    """The stored places that only a person could fill, and no command does."""
    at_start = [
        e.runs.of[0] if isinstance(e.runs, words.Runs) else e.runs
        for e in walking.sub(ns, words.Entry)
        if e.on is words.machine and e.address == "starts" and e.runs
    ]
    by_command = [
        move
        for e in ns.values()
        if isinstance(e, type) and issubclass(e, words.Entry) and e.on is words.command and e.runs
        for move in walking.moves(e.runs, ns)
    ]
    for place in walking.sub(ns, words.Place):
        if not needs_rows(place) or is_filled_by_start(ns, place, at_start):
            continue
        if not any(move.to is place and move.does in ADDS for move in by_command):
            yield (
                f"no command adds to {place.__name__}. A new copy of the app starts empty, and a command is the only way to fill it. "
                "Write an Entry on command that runs the core which adds. When the old app has no such command, "
                "a story adds it there first, so the book has it all the same"
            )


def unread_files(ns: dict[str, Any]) -> Iterator[str]:
    for place in walking.sub(ns, words.Place):
        if (
            place.at.surface is words.file
            and not place.read_by
            and any(move.to is place and move.does not in ("read", "look", "find") for move in walking.sub(ns, words.Move))
        ):
            yield f"{place.__name__} is written by the app, and nobody else is said to open it. Say who in read_by, or write At(store)"


def unfillable_places(ns: dict[str, Any]) -> Iterator[str]:
    """The places nothing fills, and the files nothing is said to open."""
    yield from empty_stores(ns)
    yield from unread_files(ns)


def cookies_shown(entry: Any) -> Iterator[tuple[str, Any]]:
    for x in walking.walk(list(vars(entry).values())):
        if isinstance(x, words.Shows) and isinstance(x.k.get("cookie"), dict):
            yield from (x.k.get("cookie") or {}).items()


def half_said_cookies(ns: dict[str, Any]) -> Iterator[str]:
    for entry in list(walking.sub(ns, words.Entry)) + list(walking.sub(ns, words.Around)):
        for cookie, said in cookies_shown(entry):
            if not isinstance(said, dict) or not {"value", "lasts", "scripts", "sites"} <= set(said):
                yield f"{entry.__name__}: the cookie {cookie} says value, lasts, scripts and sites, and one is missing"


def unopenable_app(ns: dict[str, Any]) -> Iterator[str]:
    """No page to open first, and a window that says nothing of a second start."""
    pages = [e for e in walking.sub(ns, words.Entry) if e.on is words.page]
    odd = [
        e
        for e in pages
        if isinstance(e.address, str) and not e.address.startswith("/") and e.address != "anything else"
    ]
    if odd and not any(e.address == "starts" for e in walking.sub(ns, words.Entry)):
        yield (
            f"{odd[0].__name__} has an address nobody can type, and nobody says which page opens first. "
            "Write an Entry on machine with address = 'starts' and gives = Goes(...)"
        )
    for entry in pages:
        window = getattr(entry, "opens_as", None)
        if isinstance(window, words.Window) and "again" not in window.k:
            yield f"{entry.__name__}: its Window does not say what a second start of the app does. Add again"


def held_text(entry: Any) -> str:
    """The text of everything an entry holds, apart from its reasons."""
    return " ".join(
        str(part)
        for x in walking.walk([v for name, v in vars(entry).items() if name not in ("free", "unplayed")])
        for part in [getattr(x, "of", ""), getattr(x, "k", "")]
    )


def unexplained_free(ns: dict[str, Any]) -> Iterator[str]:
    """What may differ between two runs with no reason, or is not held at all."""
    for entry in list(walking.sub(ns, words.Entry)) + list(walking.sub(ns, words.Place)):
        free = vars(entry).get("free")
        if not free:
            continue
        text = held_text(entry)
        for name, why in free.items():
            if not (isinstance(why, str) and len(why.split()) > 2):
                yield f"{entry.__name__}.free: {name} may differ, and nobody says why no one would care"
            if name not in vars(entry) and not re.search(rf"\b{re.escape(name)}\b", text):
                yield f"{entry.__name__}.free: {name} is no blank, field, header or part that it holds"


def calls_under(tree: ast.AST, word: str, ns: dict[str, Any]) -> Iterator[Any]:
    """The moves written inside a call of a word."""
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and getattr(call.func, "id", "") == word):
            continue
        for node in ast.walk(call):
            move = ns.get(getattr(node, "id", "")) if isinstance(node, ast.Name) else None
            if isinstance(move, type) and issubclass(move, words.Move) and move.to:
                yield move


def irreversible_in_together(tree: ast.AST, ns: dict[str, Any]) -> Iterator[str]:
    for move in calls_under(tree, "Together", ns):
        reads = move.does in ("read", "look", "find")
        if not reads and (
            move.to.at.surface not in (words.store, words.file)
            or getattr(getattr(move.to.at, "k", {}).get("inside"), "at", None)
        ):
            yield (
                f"{move.__name__} stands in Together, and what it does to {move.to.__name__} cannot be taken back. "
                "Only a row, or a file outside cloud, can"
            )


def unsafe_retries(tree: ast.AST, ns: dict[str, Any]) -> Iterator[str]:
    for move in calls_under(tree, "Again", ns):
        if (
            move.does == "add"
            and "taken" not in move.answers
            and any(isinstance(v, words.Keeps) and v.k.get("unique") for v in vars(move.to).values())
        ):
            yield f"{move.__name__} is tried again and does not say 'taken'. The first try may have added the row"


def unrepeatable_moves(tree: ast.AST, ns: dict[str, Any]) -> Iterator[str]:
    """The moves that Together cannot take back, or Again cannot repeat."""
    yield from irreversible_in_together(tree, ns)
    yield from unsafe_retries(tree, ns)
