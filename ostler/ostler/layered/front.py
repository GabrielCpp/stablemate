from __future__ import annotations

from ostler.layered.entries import Around, Entry, many
from ostler.layered.grammar import Refused, Said, near, word
from ostler.layered.surfaces import command


@word(
    "proof",
    "A state a play starts from, and what is then done from it.",
    machine="facts of the machine, each a name and a value with a comma between: 'language fr', 'clock 2026-01-31T09:30:00Z', 'full disk', 'no home folder'",
    fill="{the Entry of a command: how many times it is run, by which rule of the number}. The rule gives what the command `takes`. It is the only way data comes into an app that is played",
    place="{Place: the answer its stand-in gives, or the name in the `sends` of that Place that it sends back}. None is an answer nobody knows, such as a lost connection",
    build="settings of the build that is played",
    first="the steps, in order. Each is a tuple of the source, the event and what is given, as in (Studio.title, 'type', 'A boat')",
)
class World(Said):
    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        for entry in facts.get("fill") or {}:
            if not (isinstance(entry, type) and issubclass(entry, Entry) and (entry.on is command)):
                raise Refused(
                    f"World(fill=) runs commands of the app. {getattr(entry, '__name__', entry)} is not an Entry on `command`"
                )
        for place, answer in (facts.get("place") or {}).items():
            if place.sends and isinstance(answer, str) and (answer not in place.sends):
                near(f"World(place={{{place.__name__}: {answer!r}}})", place.sends)


@word(
    "proof",
    "What another company's thing does that nobody can write down, such as a model. A new app uses this same engine and version.",
    version="the exact version. Another version is another engine",
    score="the file of the book that says how answers are judged: which samples, by whom, on what question",
    pass_="the score that passes",
)
class Engine(Said):
    pass


SIZES = {"phone": (390, 844), "tablet": (820, 1180), "laptop": (1280, 800), "wide": (1920, 1080)}
THEMES = ("light", "dark")


@word(
    "the book",
    "The settings each screen is kept at, in `looks` of the Service. `ostler book look` takes one picture of each case at each of them. Left out, a laptop in a light theme.",
    size="'phone' 390 by 844 pixels, 'tablet' 820 by 1180, 'laptop' 1280 by 800, 'wide' 1920 by 1080, or several of them",
    theme="'light', 'dark' or both",
)
class Looks(Said):
    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        self.sizes, self.themes = many(facts.get("size", "laptop")), many(facts.get("theme", "light"))
        for given, known in ((self.sizes, SIZES), (self.themes, THEMES)):
            for name in given:
                if name not in known:
                    near(name, known)


@word(
    "the book",
    "The front page of a book, in `service.py`. That file imports each entry and lists it here. Its sentence says what the service does for the people who use it.",
    entries="every Entry of the book",
    shared="every Around of the book",
    looks="the `Looks` its screens are kept at",
    without="what the app does not have, with the reason: {'start', 'stop', 'settings' or 'logs': why}. A log that is there and that nobody compares says so here",
)
class Service:
    entries = ()
    shared = ()
    looks = Looks()
    without = {}

    def __init_subclass__(cls):
        super().__init_subclass__()
        if not (cls.__doc__ or "").strip():
            raise Refused(f"{cls.__name__} says in one sentence what the service does")
        for attribute in vars(cls):
            if attribute[0] != "_" and attribute not in ("entries", "shared", "looks", "without"):
                near(f"{cls.__name__}.{attribute}", ("entries", "shared", "looks", "without"))
        for name, base in (("entries", Entry), ("shared", Around)):
            for listed in getattr(cls, name):
                if not (isinstance(listed, type) and issubclass(listed, base)):
                    raise Refused(
                        f"{cls.__name__}.{name} holds {getattr(listed, '__name__', listed)!r}, which is no {base.__name__}"
                    )
