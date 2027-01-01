from __future__ import annotations

import re
from typing import Any

from ostler.layered.acts import OUT, outside
from ostler.layered.cores import Result
from ostler.layered.grammar import Reading, Refused, Said, near, span, told, word
from ostler.layered.places import Place
from ostler.layered.surfaces import Surface, page

SHARED = ("under", "body", "again", "other_method", "origins", "options")


def blanks(where, entry, given):
    """Every {blank} of an entry's address is filled, and nothing else is."""
    if not isinstance(entry, type) or issubclass(entry, Place):
        return
    want = set(re.findall("{(\\w+)", entry.address or "")) | {
        name for name, value in entry.takes.items() if isinstance(value, From) and value.of[0] == "path"
    }
    if want - set(given):
        raise Refused(f"{where} does not fill {', '.join(sorted(want - set(given)))}. Pass with_={{...}}")
    if set(given) - want - set(entry.takes):
        near(f"{where}: {sorted(set(given) - want)[0]!r}", want | set(entry.takes))


@word(
    "in",
    "One event and what it does. Its source is a part, `page`, `clock`, `app`, a Place or a Core that ended. The first Act of an entry that fits wins.",
    key="which key, signal or hook, for a key that goes down and for one let go. Keys are named 'Enter', 'Escape', 'Space', 'Tab', 'Left', 'Right', 'Up', 'Down', 'Delete', 'Backspace', a letter as printed on it, or several joined, 'Control+S'. A key that only finishes composing a character is not one",
    when="a condition on held values, on `window`, or a rule whose inputs carry the names of the event's facts, such as `dx`",
    after="how long",
    every="a time, or a rate such as '60 per second'",
    at="a time of day, '03:10', or a day and a time, 'Monday 08:00' or 'day 1 08:00' of the month",
    zone="such as 'America/Toronto', or 'the device'",
    batch="events within this time of the first count as one",
    missed="'run once', 'skip' or 'run each' when the app was not there",
    retry="an Again when it fails",
    does="one or more things to do",
    on="{Result: what to do then}, with the same acts as `does`, a `Runs` too",
    default="'kept' or 'stopped': what the surface would do by itself",
)
class Act(Said):
    def __init__(self, source, event, **facts):
        super().__init__(source, event, **facts)
        known = {name for surface in Surface.ALL.values() for name in surface.events}
        if event not in known:
            near(f"event {event!r}", known)
        for timing in ("after", "every", "batch"):
            if timing in facts and isinstance(facts[timing], str):
                span(facts[timing])


@word(
    "in",
    "Where an input comes from: 'path', 'query', 'header', 'body', 'cookie', 'argument', 'input', 'environment', 'message', 'held'.",
    name="its name there, when it is not the name used here. A dot goes one name down in a body or a message, as in 'tool_input.command'. Standard input is one JSON object when each `input` has a `name`, and with none it is the whole text",
    of="the field it is. The check ties it to every place that gives or takes that field",
    wrong="the Result of a bad value, and of a missing one when nothing else is said. Its answer may name the input, and shows it as it came",
    missing="the Result when nobody gave one, where it differs from `wrong`",
    starts="value when nobody gave one",
    check="a rule from what came to the value. An address, a header or a command line always gives it text. None means it is wrong. The limits of the field are looked at after it",
    before="where an option stands on a command line before a word of the address: that word, or a word position (1 is right after the program)",
    repeat="True when a list option is passed once per item, as in '--tag a --tag b'",
)
class From(Said):
    PLACES = ("path", "query", "header", "body", "cookie", "argument", "input", "environment", "message", "held")

    def __init__(self, place, **facts):
        if place not in self.PLACES:
            near(f"From({place!r})", self.PLACES)
        if "before" in facts and not (isinstance(facts["before"], str) or (isinstance(facts["before"], int) and not isinstance(facts["before"], bool) and facts["before"] >= 0)):
            raise Refused("From(before=) is a word of the address, or a word position from 0")
        if "repeat" in facts and not isinstance(facts["repeat"], bool):
            raise Refused("From(repeat=) is True or False")
        super().__init__(place, **facts)


@word(
    "in",
    "The address of another entry, or of a Place outside the app, given out as a value. `with_` fills each blank of that address with a field.",
    **{"with_": "{blank: field}"},
    **OUT,
)
class Leads(Said):
    def __init__(self, entry, **facts):
        super().__init__(entry, **facts)
        outside("Leads", (entry,), facts)
        blanks(f"Leads({getattr(entry, '__name__', entry)})", entry, facts.get("with_", {}))


@word("in", "What an entry gives back or shows, by the facts of its surface.")
class Shows(Said):
    def __init__(self, surface, **facts):
        for fact in facts:
            if fact.replace("_", " ") not in surface.shows:
                near(f"Shows({surface.name}, {fact}=)", surface.shows)
            told(f"Shows({fact}=)", facts[fact])
        if "raises" in facts and "error" not in facts:
            raise Refused("Shows(raises=) needs `error`, the name a caller catches")
        self.of, self.k = ((surface,), facts)


@word(
    "in",
    "One way in. Set `on` to its surface, `address` (what the caller names, or the Place whose messages or changes start it), `open_to`, `takes`, `runs`, and `answers` with a Shows for each Result, or a tuple of Shows when an end also says something elsewhere, such as a line on standard error. `says_nothing_on` lists each Result nobody is told of. `free` names what may differ between two runs or two apps, as in `free = {\"seconds\": \"it counts from when the page loaded\"}`. Each name is a blank, a field, a header or a part that this one holds, and its value says why nobody who meets it would care. `unplayed` says why no play can meet an end, as in `unplayed = {CardStolen: 'only the bank can refuse a card so'}`, or one text for the whole entry. `acts` lists what it does at a time or on an event, as in `Act(clock, \"at\", ...)`. `at_most` is how many run at once in one copy of the app, such as '10 at once', and the next one waits. `within` is the longest time for one answer. An entry that decides nothing sets `gives`, one Shows, in place of `runs` and `answers`. The address 'anything else' is what no other entry of the surface has. On a command it may take one argument, which is all that was typed after the program. Where the commands of the book start with different words, it is the whole line. `open_to` is 'everyone', or the Result that lets a caller in: the core that ends in it runs first, and each of its other ends is answered too.",
)
class Entry:
    on = None
    address: Any = ""
    hears = None
    takes = {}
    runs = None
    answers = {}
    gives = None
    acts = ()
    KNOWN = (
        "on",
        "address",
        "takes",
        "runs",
        "answers",
        "acts",
        "layout",
        "head",
        "when",
        "within",
        "at_most",
        "says_nothing_on",
        "order",
        "says",
        "free",
        "open_to",
        "gives",
        "unplayed",
        *SHARED,
    )

    def __init_subclass__(cls):
        opens(cls)
        if cls.__bases__[0].__name__ == "Entry" and cls.on is None:
            raise Refused(f"{cls.__name__} names no surface")
        for name, value in vars(cls).items():
            if name[0] != "_" and name not in cls.KNOWN and isinstance(value, (str, int, float, dict)):
                near(f"{cls.__name__}.{name}", cls.KNOWN)
        address_from_place(cls)
        path_inputs_are_blanks(cls)


def address_from_place(entry):
    """Turns an address given as a Place into its text, and refuses any other that is no text."""
    if isinstance(entry.address, type) and issubclass(entry.address, Place):
        entry.hears = entry.address
        where = entry.hears.at.of[1]
        entry.address = where if isinstance(where, str) else entry.hears.__name__
    if entry.address is not None and (not isinstance(entry.address, str)):
        raise Refused(
            f"{entry.__name__}.address is a text, or the Place whose messages or changes start it, not {type(entry.address).__name__}"
        )


def path_inputs_are_blanks(entry):
    paths = set(re.findall("{(\\w+)", entry.address or ""))
    for name, value in entry.takes.items():
        if isinstance(value, From) and value.of[0] == "path" and (value.k.get("name", name) not in paths):
            raise Refused(
                f"{entry.__name__} takes {name} from the path, and the address {entry.address!r} has no {{{value.k.get('name', name)}}}"
            )


def opens(c):
    """Refuses an open_to that is neither 'everyone' nor a Result."""
    who = getattr(c, "open_to", None)
    who = who if isinstance(who, tuple) else (who,)
    for result in who:
        if result not in (None, "everyone") and (not (isinstance(result, type) and issubclass(result, Result))):
            raise Refused(f"{c.__name__}: open_to is 'everyone' or the Result that lets a caller in, such as SignedIn")


def many(x):
    return x if isinstance(x, tuple) else () if x is None else (x,)


@word("in", "An Entry on a page, with `layout`, `acts` and `head`.")
class Screen(Entry):
    on = page
    layout = None


@word(
    "in",
    "What a group of entries shares. Set `entries`: 'all', a tuple of them, or the start of their addresses. Set `open_to`, `takes` (what the core of `open_to` reads), `answers`, `adds` (a Shows whose facts are put on every answer, or a tuple with a Shows on `command` for the line each of them prints, where {method}, {path}, {address} with its query, {pattern} with its blanks open and {status} name the call), `on`, `unplayed` and `frame` (a layout with Inside()). For a call it also sets `under` (what stands before each address, such as '/api', or '' for nothing), `body` (a Body), `again` (which value counts when a name of the query or an option is given twice: 'first', 'last' or a Result), `other_method` (the Shows for an address asked with a method it does not have, or 'anything else' when that entry answers. {methods} is the methods it has, by letter, and {methods_and_head} counts HEAD where there is a GET) and `origins` (an Origins). For a command it also sets `options` (an Options). The answers of `other_method` and of the `asks` of an Origins say every header themselves. What an entry says itself wins.",
)
class Around:
    entries = "all"
    on = None
    takes = {}
    answers = {}
    open_to = None
    adds = None
    frame = None
    acts = ()
    free = None

    def __init_subclass__(cls):
        known = ("entries", "on", "takes", "answers", "open_to", "adds", "frame", "acts", "free", "unplayed", *SHARED)
        for name in vars(cls):
            if name[0] != "_" and name not in known:
                near(f"{cls.__name__}.{name}", known)
        opens(cls)


class _Win:
    FACTS = (
        "width",
        "height",
        "place",
        "focused",
        "work_area",
        "colours",
        "language",
        "touch",
        "printing",
        "visible",
    )

    def __getattr__(self, fact):
        if fact not in self.FACTS:
            near(f"window.{fact}", self.FACTS)
        return Reading(self, fact)


window = _Win()

app = "app"

every_page = "every page"


@word(
    "in",
    "The app's own window at start. A Screen says it in `opens_as`.",
    first="its size inside the frame, such as '900 x 640'",
    least="the smallest one",
    place="where it opens: 'middle', or left and top",
    title="the page's title",
    most="'work area' or a size",
    closes="what closing does",
    remembers="'size', 'place' or both. The computer keeps it for the next start, and `first` and `place` then count only the first time",
    again="what a second start of the app does: 'front', which shows the window that is open as it stands and runs nothing, or 'new window'",
)
class Window(Said):
    pass
