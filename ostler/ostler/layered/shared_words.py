"""The words for how a call, a command line and a page of another site are read, said once for many entries."""
from __future__ import annotations

from typing import Any

from ostler.layered.cores import Result
from ostler.layered.grammar import Refused, Said, near, word

EMPTY, IGNORED, ELSE = "empty", "ignored", "anything else"
FIRST_OR_LAST = ("first", "last")
NOT_LOOKED_AT = "not looked at"


def is_end(value: Any) -> bool:
    return isinstance(value, type) and issubclass(value, Result)


def one_of(where: str, value: Any, *known: str) -> None:
    """Refuses a value that is neither a Result nor one of a few words."""
    if not is_end(value) and value not in known:
        near(f"{where}={value!r}", (*known, "a Result"))


class Asks(Said):
    """A word that has to say each of its facts."""

    ASKED: tuple[str, ...] = ()

    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        for name in self.ASKED:
            if name not in facts:
                raise Refused(f"{type(self).__name__}() does not say {name}: {self.ARGS[name]}")


@word(
    "in",
    "How the body of a call is read, before any value is taken from it. An Around says it once in `body`, and an entry with another reading says its own. It is read after the caller is let in unless `before_gate=True`.",
    missing="the Result when there is no body, or 'empty' when that counts as an object with nothing in it",
    unreadable="the Result when the body is no JSON object",
    after="the Result when more text follows the object, or 'ignored'",
    capitals="'same' when `Title` is read as `title`, or 'other' when it is another name",
    longest="the most bytes, or 'no limit'",
    too_large="the Result when it is longer",
    before_gate="True when the app parses and sizes the body before the `open_to` gate runs",
)
class Body(Asks):
    ASKED = ("missing", "unreadable", "after", "capitals", "longest")

    def __init__(self, **facts):
        super().__init__(**facts)
        one_of("Body(missing=)", facts["missing"], EMPTY)
        one_of("Body(unreadable=)", facts["unreadable"], EMPTY)
        one_of("Body(after=)", facts["after"], IGNORED)
        if facts["capitals"] not in ("same", "other"):
            near(f"Body(capitals={facts['capitals']!r})", ("same", "other"))
        if facts["longest"] != "no limit" and not isinstance(facts["longest"], int):
            raise Refused("Body(longest=) is a number of bytes, or 'no limit'")
        if isinstance(facts["longest"], int) != is_end(facts.get("too_large")):
            raise Refused("Body() says `too_large`, the Result of a longer body, when and only when `longest` is a number")
        if "before_gate" in facts and not isinstance(facts["before_gate"], bool):
            raise Refused("Body(before_gate=) is True or False")

    def ends(self) -> list[type]:
        return [value for value in self.k.values() if is_end(value)]


@word(
    "in",
    "How the options of a command line are read. An Around on `command` says it once in `options`, and an entry with another reading says its own.",
    unknown="the Result of an option nobody knows, 'ignored', or 'anything else' when the entry of that address answers",
    equals="'read' when `--name=value` is the same as `--name value`, else the Result, or 'anything else'",
)
class Options(Asks):
    ASKED = ("unknown", "equals")

    def __init__(self, **facts):
        super().__init__(**facts)
        one_of("Options(unknown=)", facts["unknown"], IGNORED, ELSE)
        one_of("Options(equals=)", facts["equals"], "read", ELSE)

    def ends(self) -> list[type]:
        return [value for value in self.k.values() if is_end(value)]


@word(
    "in",
    "What a page of another site gets when it calls the app. First the sites that are let in: 'any', a tuple of addresses, or a Setting that lists them with commas. An Around says it in `origins`, and says 'not looked at' when the app answers each caller the same.",
    allowed="the Shows that is put on each answer to a site that is let in. {origin} is its address",
    other="the same for any other site. With a `status` it is the whole answer",
    asks="the whole answer when the browser of a site that is let in asks first which methods it may use, with OPTIONS. {method} is the one it asks for",
    asks_other="the same for any other site",
)
class Origins(Asks):
    ASKED = ("allowed", "other", "asks", "asks_other")

    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        if len(of) != 1:
            raise Refused("Origins() names first who is let in: 'any', a tuple of addresses, or a Setting")
