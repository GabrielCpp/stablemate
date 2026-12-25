from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ostler.layered.grammar import WORDS, Reading, Refused, Said, near, span, word
from ostler.layered.moves import Move


@word(
    "core",
    "One way a core can end. Its fields are what it tells. A field taken from a record, such as `title = Ticket.title`, becomes what the page shows for that field of that record, in every part of the page. The record is picked by the `unique` field the Result gives, or else by the one the core was given.",
)
class Result:
    def __init__(self, **fields):
        for field in fields:
            if not hasattr(type(self), field):
                near(f"{type(self).__name__}({field}=)", [x for x in vars(type(self)) if x[0] != "_"])
        self.__dict__.update(fields)


@word(
    "core",
    "What the app decides. `results` lists every end, `run` yields moves and returns a Result. Each input of `run` names the field it is, as in `run(self, id: Note.id)`.",
)
class Core:
    results = ()
    run: Callable[..., Any]

    def __init__(self, **inputs):
        self.__dict__.update(inputs)

    def __init_subclass__(cls):
        if not cls.results:
            raise Refused(f"{cls.__name__} names no results")
        if not hasattr(cls, "run"):
            raise Refused(f"{cls.__name__} has no run")
        for name in cls.run.__code__.co_names:
            if name in WORDS and WORDS[name].GROUP == "layout" and (cls.run.__globals__.get(name) is WORDS[name]):
                raise Refused(f"{cls.__name__} uses {name}, which is no word of a core")


@word(
    "core",
    "Moves that are all kept or none. When one is refused or the app stops, what the others wrote is taken back, a file included. Nobody else reads a half of it. A write in it is to a row, or to a file outside `cloud`. A read may stand there too.",
)
class Together(Said):
    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        for move in of:
            if not isinstance(move, Move):
                raise Refused(
                    "Together takes moves, each with its inputs, as in `kept, gone = yield Together(KeepNote(title=title), DropDraft(id=id))`"
                )


@word(
    "core",
    "Only one at a time under this name. Gives late when the turn did not come. The turn is let go when the block ends, or when the copy that holds it has crashed or been killed. Time alone never takes it.",
    within="longest wait for the turn. It does not bound the work done in it",
    across="'app', 'machine' or 'every copy'",
    waiting="how many may wait. One more is late at once",
)
class Alone(Said):
    READS = ("late",)
    late = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@word("core", "Goes on after the answer left.", within="longest time for the work done after the answer")
class AfterAnswer(Said):
    pass


@word(
    "core",
    "One core or move for each item.",
    at_most="how many at once",
    order="'as listed' or 'any'",
    on_refusal="'stop' or 'go on'",
)
class ForEach(Said):
    pass


@word("core", "Lets time pass. Two times mean one drawn between them.")
class Wait(Said):
    def __init__(self, *times):
        for time in times:
            if not isinstance(time, (Said, Reading)):
                span(time)
        super().__init__(*times)


@word(
    "core",
    "A number drawn between two ends, each as likely. As a wait it is in seconds, and may be a fraction.",
    whole="only whole numbers",
)
class Between(Said):
    pass


@word(
    "core",
    "Random numbers that come out the same each time from one start. `by` names the published generator. A rule gets them as a list, in the order it uses them.",
    by="the generator, such as 'MT19937', with its published number to a value between 0 and 1",
    most="how many the rule may use",
)
class Seeded(Said):
    pass


@word(
    "core",
    "Looks again until it is true. Gives late when time ran out.",
    every="time between two looks",
    within="longest time in all",
)
class Until(Said):
    READS = ("late",)


@word(
    "core",
    "Tries a move again until an answer is not worth another try, and gives the last answer.",
    times="how many tries in all, the first one counted, or 'until it works'",
    after="the wait between two tries: one time, a tuple with one time for each gap whose last one serves every gap after it, a Between drawn anew for each gap, or a rule that gets the number of tries made",
    on="the answers worth another try. Every refusal when left out",
    spread="a share of the time drawn at random",
)
class Again(Said):
    pass


@word(
    "core",
    "Stops something that runs: a Runs, a started program, a line.",
    gently="signal and time before it is forced",
)
class Stop(Said):
    pass


@word(
    "core",
    "The pieces of a running move, or of an Again around one, whose answer comes when the first piece does, each through a rule that also gets what the last one left.",
    through="the rule each piece goes through. It gets the piece and what it gave for the one before",
    starts="what the rule gets first",
    silence="longest time without a piece",
    within="longest time in all",
)
class Pieces(Said):
    pass
