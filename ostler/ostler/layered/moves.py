from __future__ import annotations

from typing import Any

from ostler.layered.grammar import Reading, Refused, near, told, word
from ostler.layered.surfaces import DRIVES


@word(
    "out",
    "One thing done to a place. Set `to`, `does`, what it `takes` and `gives` by fact, its `answers`, `changes` for the fields it writes, and `within`. `rows` says which rows: the unique field that picks one, or a Listed for several. One row gives its fields by name, and several give `rows`. `only_if` is a condition between a field of the row and a field the move takes, as in `Lots.high < Offer.cents`, or a rule that gets the row's fields and the move's `takes` by name. The place looks at it in the same step as the write. A write that finds no such row answers `nothing`, and one that repeats a unique value answers `taken`. An answer not listed counts as `None`, no answer at all.",
)
class Move:
    to: Any = None
    does: Any = None
    takes = {}
    gives = {}
    answers = {}
    KNOWN = (
        "to",
        "does",
        "takes",
        "gives",
        "answers",
        "within",
        "silence",
        "only_if",
        "changes",
        "path",
        "pace",
        "channel",
        "hold",
        "points",
        "rows",
    )

    def __init_subclass__(cls):
        if cls.to is None:
            return
        surface = cls.to.at.surface
        if cls.does not in surface.moves:
            near(f"{cls.__name__}.does = {cls.does!r} on {surface.name}", surface.moves)
        known_attributes(cls)
        for attribute in ("takes", "gives", "only_if", "rows", "path", "pace"):
            told(f"{cls.__name__}.{attribute}", getattr(cls, attribute, None))
        condition_is_a_condition(cls)
        answers_named(cls, surface)

    def __init__(self, **given):
        self.__dict__.update(given)


def known_attributes(move):
    """Refuses an attribute that a move does not have."""
    for attribute in vars(move):
        if not attribute.startswith("_") and attribute not in move.KNOWN:
            near(
                f"{move.__name__}.{attribute}",
                ("takes", "gives", "answers", "within", "silence", "only_if", "changes", "rows", *DRIVES),
            )


def condition_is_a_condition(move):
    condition = getattr(move, "only_if", None)
    if condition is not None and (not isinstance(condition, Reading)) and (type(condition).__name__ != "function"):
        raise Refused(
            f"{move.__name__}.only_if is a condition such as Lots.high < Offer.cents, or a rule. A value that must not repeat is said by unique=True on its Keeps"
        )


def answers_named(move, surface):
    """Refuses a second name for nothing or taken, and a move silent on no answer."""
    for answer in move.answers:
        if answer in ("missing", "absent", "not found", "none", "duplicate", "exists") and surface.name in (
            "file",
            "store",
            "cloud",
        ):
            raise Refused(
                f"{move.__name__}: {answer!r} has one name here. Write 'nothing' when nothing is there, and 'taken' when a unique value repeats"
            )
    if None not in move.answers:
        raise Refused(f"{move.__name__} does not say what no answer does")
