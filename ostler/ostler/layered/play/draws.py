"""The values a book leaves the app to draw: a made-up one stands in until the app shows its own."""
from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from typing import Any

from ostler import words
from ostler.layered.links import root

marks: Any = vars(re)["_constants"]
patterns: Any = vars(re)["_parser"]

IDS = {
    "uuid 4": r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
    "uuid 7": r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
    "ulid": r"[0-7][0-9A-HJKMNP-TV-Z]{25}",
    "counted": r"\d+",
}
TIME = re.compile(r"\d{4}-\d\d-\d\d([T ])\d\d:\d\d(:\d\d)?(\.\d+)?(Z|[+-]\d\d:?\d\d)?")
COUNTED_FROM = 900_000_000
ANYTHING = "\ue000"


class Unsaid(Exception):
    """The play cannot work out what the book asks here, so the step counts as never tried."""


def written(moment: datetime, shape: str) -> str:
    """A moment in the form of an example, in the zone the example shows."""
    if shape.isdigit():
        return str(int(moment.timestamp() * 10 ** max(0, len(shape) - 10)))
    found = TIME.fullmatch(shape)
    if not found:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", shape):
            return moment.strftime("%Y-%m-%d")
        raise Unsaid(f"a time written as {shape}")
    zone = datetime.fromisoformat(shape).tzinfo
    local = moment.astimezone(zone) if zone else moment
    text = local.strftime(f"%Y-%m-%d{found[1]}%H:%M" + (":%S" if found[2] else ""))
    if found[3]:
        text += f".{local.microsecond:06d}".ljust(10, "0")[: len(found[3])]
    return text + (found[4] or "")


def moment_of(text: str) -> datetime | None:
    if not TIME.fullmatch(text):
        return None
    told = datetime.fromisoformat(text)
    return told if told.tzinfo else told.replace(tzinfo=UTC)


def fitting(pattern: str, number: int) -> str:
    """A text the pattern takes, another one for each number."""
    left = [number]

    def pick(choices: int) -> int:
        left[0], chosen = divmod(left[0], choices)
        return chosen

    def one(kind: Any, told: Any) -> str:
        if kind is marks.LITERAL:
            return chr(told)
        if kind is marks.IN:
            letters = [letter for letter in map(chr, range(32, 127)) if re.fullmatch(_class(told), letter)]
            return letters[pick(len(letters))]
        if kind in (marks.MAX_REPEAT, marks.MIN_REPEAT):
            least, most, inner = told
            return "".join(every(inner) for _ in range(max(least, min(most, 1))))
        if kind is marks.SUBPATTERN:
            return every(told[3])
        if kind is marks.BRANCH:
            return every(told[1][pick(len(told[1]))])
        if kind is marks.ANY:
            return "abcdefghij"[pick(10)]
        if kind is marks.AT:
            return ""
        raise Unsaid(f"a text of the form {pattern}")

    def every(parts: Any) -> str:
        return "".join(one(kind, told) for kind, told in parts)

    return every(patterns.parse(pattern))


def _class(told: Any) -> str:
    out = ""
    for kind, value in told:
        if kind is marks.NEGATE:
            out += "^"
        elif kind is marks.LITERAL:
            out += re.escape(chr(value))
        elif kind is marks.RANGE:
            out += f"{re.escape(chr(value[0]))}-{re.escape(chr(value[1]))}"
        else:
            out += {marks.CATEGORY_DIGIT: r"\d", marks.CATEGORY_WORD: r"\w", marks.CATEGORY_SPACE: r"\s"}.get(value, "")
    return f"[{out}]"


class Draws:
    """What the app draws. A stand-in value is swapped for the app's own the first time the app shows it."""

    def __init__(self) -> None:
        self.count = 0
        self.last = 0.0
        self.drawn: dict[tuple[int, str, str], str] = {}
        self.forms: dict[str, str] = {}
        self.bound: dict[str, str] = {}
        self.moved: dict[str, str] = {}
        self.shown: set[str] = set()
        self.growing: dict[str, tuple[words.Field, int]] = {}
        self.greatest: dict[words.Field, str] = {}

    def draw(self, field: words.Field) -> Any:
        field = root(field)
        how, shape = field.k.get("drawn"), field.k.get("shape", "")
        if how is None:
            raise Unsaid(f"a drawn {field.__dict__.get('name')}, which says no `drawn`")
        self.count += 1
        key = (self.count, how, shape)
        if key not in self.drawn:
            self.drawn[key] = self.clock(shape) if how == "clock" else self.made(how, shape, self.count)
            self.forms[self.drawn[key]] = _form(how, shape)
        made = self.drawn[key]
        if field.k.get("grows"):
            self.growing[made] = field, self.count
        return int(made) if field.of and field.of[0] is int else made

    def clock(self, shape: str) -> str:
        """A moment about now that no other stand-in and no value of the app has, as far as the form can tell moments apart."""
        step = 0.001 if "." in shape or len(shape) > 10 and shape.isdigit() else 1.0
        self.last = max(time.time(), self.last + step)
        text = written(datetime.fromtimestamp(self.last, UTC), shape)
        return self.clock(shape) if step < 1 and text in self.shown else text

    def made(self, how: str, shape: str, number: int) -> str:
        if how == "counted":
            return str(COUNTED_FROM + number)
        if how == "random":
            return fitting(shape, number * 7919 + 104_729**3)
        if how == "ulid":
            return f"01{number:024d}"
        return f"{number:08x}-0000-{how[-1]}000-8000-{number:012x}"

    def inside(self, text: str) -> list[str]:
        """The stand-ins that stand in a text, the longest first."""
        return sorted((made for made in self.forms if made in text), key=len, reverse=True)

    def open(self, text: str) -> bool:
        return any(made not in self.bound for made in self.inside(text))

    def own(self, value: Any) -> Any:
        """A value with the app's own in place of each stand-in it has shown."""
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, int):
            return int(self.bound.get(str(value), value))
        if isinstance(value, str):
            for made in self.inside(value):
                if made in self.bound or made in self.moved:
                    return self._swapped(value)
        if isinstance(value, dict):
            return {name: self.own(each) for name, each in value.items()}
        if isinstance(value, words.Record):
            return type(value)(**self.own(vars(value)))
        return [self.own(each) for each in value] if isinstance(value, list) else value

    def _swapped(self, text: str) -> str:
        known = {**self.moved, **self.bound}
        return re.sub("|".join(map(re.escape, self.inside(text))), lambda found: known.get(found[0], found[0]), text)

    def before(self, made: str, shown: str) -> str:
        """An earlier value of the same field that is not smaller, when the book says they grow."""
        if made not in self.growing:
            return ""
        field, number = self.growing[made]
        earlier = [self.greatest.get(field, ""), *(own for other, own in self.bound.items()
                   if self.growing.get(other, (None, number))[0] is field and self.growing[other][1] < number)]
        return next((each for each in earlier if each.encode() >= shown.encode()), "")

    def bind(self, made: str, shown: str) -> None:
        """Learns the app's own value. Another stand-in that looks like it takes another look."""
        if shown in self.forms and shown not in self.bound and shown != made and TIME.fullmatch(shown):
            other = self.clock(shown)
            self.forms[other] = self.forms[shown]
            self.moved[shown] = other
        self.bound[made] = shown
        self.shown.add(shown)

    def mark(self) -> tuple[dict[str, str], dict[str, str]]:
        return dict(self.bound), dict(self.moved)

    def back(self, mark: tuple[dict[str, str], dict[str, str]]) -> None:
        self.bound, self.moved = dict(mark[0]), dict(mark[1])

    def forget(self) -> None:
        """Drops what was learned, once every place holds the app's own values."""
        for made, own in self.bound.items():
            if made in self.growing:
                field = self.growing.pop(made)[0]
                self.greatest[field] = max(self.greatest.get(field, ""), own, key=str.encode)
        for made in {*self.bound, *self.moved}:
            self.forms.pop(made, None)
        self.bound, self.moved = {}, {}


def _form(how: str, shape: str) -> str:
    if how == "clock":
        return re.sub(r"\d", r"\\d", re.sub(r"[.+]", r"\\\g<0>", shape))
    return shape if how == "random" else IDS[how]
