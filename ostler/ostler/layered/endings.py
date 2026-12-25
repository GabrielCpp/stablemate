from __future__ import annotations

from typing import Any

from ostler.layered.cores import Core
from ostler.layered.entries import Around, Entry, From, Screen, many
from ostler.layered.grammar import Refused
from ostler.layered.laws import shown
from ostler.layered.places import Place
from ostler.layered.surfaces import call, command, line
from ostler.layered.wiring import covers, gates, options, shared, sub_of, takes_from


def spare(e):
    raise Refused(
        f"{e.__name__}.runs is the word for the Core an entry starts, and it holds something else here. Give that line another name"
    )


def finish(ns):
    """What only the whole book shows: every end is answered once, by the entry or by what surrounds it."""
    put_under(ns)
    shared_line_names(ns)
    for around in sub_of(ns, Around):
        malformed_entries(around)
    for entry in sub_of(ns, Entry):
        if entry is not Screen:
            unanswered_ends(ns, entry)


def put_under(ns: dict[str, Any]) -> None:
    """Gives each call the whole address a caller names, and keeps the one its file writes."""
    for entry in sub_of(ns, Entry):
        under = shared(ns, entry, "under") if entry.on is call else None
        if under and (under[0] != "/" or under[-1] == "/"):
            raise Refused(f"under={under!r} is the start of an address, such as '/api', or '' for nothing")
        if under and entry.address != "anything else" and "written" not in vars(entry):
            entry.written = entry.address
            method, _, path = entry.address.partition(" ")
            entry.address = f"{method} {under}{path}"


def shared_line_names(ns: dict[str, Any]) -> None:
    """Refuses an entry whose address only happens to be a line's name."""
    lines = {
        place.at.of[1]: place
        for place in sub_of(ns, Place)
        if place.at and place.at.surface is line and isinstance(place.at.of[1], str)
    }
    for entry in sub_of(ns, Entry):
        if entry.on is line and entry.hears is None and (entry.address in lines):
            raise Refused(
                f"{entry.__name__} and {lines[entry.address].__name__} share only a name. Write address = {lines[entry.address].__name__}"
            )


def run_results(entry: Any) -> Any:
    if isinstance(entry.runs, type) and issubclass(entry.runs, Core):
        return entry.runs.results
    return () if entry.runs is None else spare(entry)


def unanswered_ends(ns: dict[str, Any], entry: Any) -> None:
    """Refuses an end of an entry's run, input or gate that nothing answers."""
    around = {result for a in sub_of(ns, Around) if covers(a, entry) for result in a.answers}
    told = set(entry.answers) | around | set(many(getattr(entry, "says_nothing_on", ())))
    for result in run_results(entry):
        if result not in told:
            raise Refused(f"{entry.__name__} does not say what {result.__name__} gives")
    unanswered_wrong_inputs(entry, told)
    unanswered_readings(ns, entry, told)
    unanswered_gate_ends(ns, entry, told)


def unanswered_wrong_inputs(entry: Any, told: set[Any]) -> None:
    ends = {v.k[said] for v in entry.takes.values() if isinstance(v, From) for said in ("wrong", "missing") if said in v.k}
    if issubclass(entry, Screen):
        ends = {result for result in ends if not shown(entry, result)}
    for result in ends - told:
        raise Refused(f"{entry.__name__} does not say what {result.__name__} gives, the end of a wrong input")


def unanswered_readings(ns: dict[str, Any], entry: Any, told: set[Any]) -> None:
    """Refuses an end of the way a body or an option is read that nothing answers."""
    read = {"body": bool(takes_from(ns, entry, "body")), "options": entry.on is command and bool(options(ns, entry))}
    for name in (name for name, met in read.items() if met):
        for result in getattr(shared(ns, entry, name), "ends", list)():
            if result not in told:
                raise Refused(f"{entry.__name__} does not say what {result.__name__} gives, an end of `{name}`")


def unanswered_gate_ends(ns: dict[str, Any], entry: Any, told: set[Any]) -> None:
    for core, through in gates(ns, entry):
        for result in core.results:
            if result is not through and result not in told:
                raise Refused(
                    f"{entry.__name__} is open to {through.__name__}, and nothing says what {result.__name__} gives, another end of {core.__name__}"
                )


def malformed_entries(around: Any) -> None:
    given = around.entries
    if any(isinstance(one, str) for one in given) if isinstance(given, tuple) else given != "all" and not given.startswith("/"):
        raise Refused(
            f"{around.__name__}.entries is 'all', a tuple of entries, or the start of an address such as '/admin/'"
        )
