"""Plays the screens of a book: works out which acts reach something new, then does them on the app and compares."""
from __future__ import annotations

import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered.links import many
from ostler.layered.play import cases
from ostler.layered.play.browser import Lost, Shown, Window, until
from ostler.layered.play.draws import Draws, Unsaid
from ostler.layered.play.drawn import WORDS, Line, lines, on_top, together
from ostler.layered.play.look import Camera
from ostler.layered.play.matching import Difference, brief, fitted
from ostler.layered.play.memory import usual
from ostler.layered.play.outside import Outside, is_flag, refuse_unknown
from ostler.layered.play.page import Event, Sheet, key_of

DEEPEST = 6
MOST = 400
SETTLES = 3.0
SEEN_BEFORE = 0.4
UNSEEN = re.compile(r"[\s\ufeff]+")
DROPPED = re.compile("[\u200b\u00ad]")
OPEN = "open"
NOWHERE = "/no-such-page"
TYPED = ("textbox", "searchbox", "spinbutton")
PRESSED = ("button", "link", "checkbox", "switch", "radio", "tab", "menuitem")


@dataclass
class Walked:
    """What came of one path on the app."""

    text: str = ""
    steps: int = 0
    reached: set[tuple[str, str]] = field(default_factory=set)
    differences: list[Difference] = field(default_factory=list)
    gone: list[Unsaid] = field(default_factory=list)
    screenshots: list[Path] = field(default_factory=list)


class Pages:
    def __init__(self, ns: dict[str, Any], pick: cases.Picker, window: Window, outside: Outside | None, camera: Camera | None = None) -> None:
        self.camera = camera
        self.ns, self.pick, self.memory = ns, pick, pick.memory
        self.window, self.outside = window, outside
        self.tried: dict[Any, list[tuple[str, str]]] = {}
        self.gone: dict[str, Unsaid] = {}
        self.known: set[str] = set()

    def play(self, entry: Any, sends: dict[str, Any], most: int) -> Iterator[Walked]:
        self.gone = {}
        paths = self.paths(entry, sends)
        yield Walked(gone=[*self.gone.values()])
        for path in paths:
            if most <= 0:
                return
            before = len(self.memory.sent)
            came = self.walked(entry, sends, path)
            most -= bool(came.differences)
            yield came
            changed = [call for call in self.memory.sent[before:] if getattr(type(call.move), "changes", None)]
            if changed and not came.differences and not came.gone:
                back = self.walked(entry, sends, [Event(OPEN)])
                back.text += f" after {came.text}"
                most -= bool(back.differences)
                yield back

    def walked(self, entry: Any, sends: dict[str, Any], path: list[Event]) -> Walked:
        sheet, came = Sheet(self.ns, self.memory), Walked()
        done = list[str]()
        try:
            for event in path:
                kept = self.memory.snapshot()
                try:
                    came.differences = self.step(sheet, entry, sends, event, done)
                except Unsaid as gone:
                    self.memory.restore(kept)
                    came.gone.append(gone)
                    break
                came.steps += 1
                self._capture(came, f"{entry.__name__}-{done[-1] if done else event.what}")
                if came.differences:
                    break
        except Lost as lost:
            came.differences = [Difference(f"page: {lost}")]
            self._capture(came, f"{entry.__name__}-lost")
        self.memory.settle()
        came.text, came.reached = ", ".join(done), {*sheet.ended, (entry.__name__, "")}
        return came

    def _capture(self, came: Walked, label: str) -> None:
        take = getattr(self.window, "screenshot", None)
        if take is None:
            return
        shot = take(label)
        if shot is not None:
            came.screenshots.append(shot)

    def paths(self, entry: Any, sends: dict[str, Any]) -> list[list[Event]]:
        """The shortest ways to each act, each end and each part, found in the book before the app is touched."""
        kept, met = list[list[Event]](), set[Any]()
        known, seen = [[Event(OPEN)]], set[str]()
        tried = 0
        while known and tried < MOST:
            path = known.pop(0)
            tried += 1
            before = self.memory.snapshot()
            try:
                sheet, cells, asked = self.thought(entry, sends, path)
                if cells - met:
                    met |= cells
                    kept.append(path)
                if not path[-1].told:
                    known += [[*path[:-1], replace(path[-1], told={move: answer})] for move, answer in asked]
                state = str([*map(str, lines(sheet)), sheet.address, *map(str, sheet.held.values())])
                if state not in seen and len(path) < DEEPEST and sheet.entry is entry:
                    seen.add(state)
                    known += [[*path, event] for event in self.events(sheet)]
            except Unsaid as gone:
                self.gone.setdefault(str(gone), gone)
            finally:
                self.memory.restore(before)
        return [path for path in kept if not any(one is not path and one[: len(path)] == path for one in kept)]

    def thought(self, entry: Any, sends: dict[str, Any], path: list[Event]) -> tuple[Sheet, set[Any], list[Any]]:
        sheet, asked, typed = Sheet(self.ns, self.memory), list[Any](), ""
        act, began = None, 0
        for event in path:
            began, sent = len(sheet.ended), len(self.memory.sent)
            act = None if event.what == OPEN else sheet.act_for(event)
            self.happen(sheet, entry, sends, event)
            sheet.finish()
            asked = [one for call in self.memory.sent[sent:] for one in others(type(call.move))]
            typed = event.why if event.what == "type" else typed
        last = path[-1]
        cells = {(id(act) if act else (last.what, id(last.part), last.value), typed, *sheet.ended[began:])}
        return sheet, cells | {id(line.part) for line in lines(sheet) if line.part}, asked

    def happen(self, sheet: Sheet, entry: Any, sends: dict[str, Any], event: Event) -> None:
        self.memory.told = event.told
        if event.what == OPEN:
            sheet.open(entry, sends)
        else:
            sheet.do(event)

    def events(self, sheet: Sheet) -> Iterator[Event]:
        """What a person can do on the page now. A list is tried on its first row and on its last."""
        found = [line for line in on_top(lines(sheet)) if line.part is not None and not line.off]
        for line in found:
            rows = [one.row for one in found if one.part is line.part]
            if line.row is not None and line.row is not rows[0] and line.row is not rows[-1]:
                continue
            if line.role in PRESSED:
                yield Event("press", line.part, line.row)
                yield from (Event("key", line.part, line.row, key) for key in sorted(keys_of(sheet, line.part)))
            elif line.role in TYPED:
                yield from (Event("type", line.part, line.row, value, why) for why, value in self.texts(sheet, line.part))
                yield from (Event("key", line.part, line.row, key) for key in sorted(keys_of(sheet, line.part) | {"Enter"}))

    def texts(self, sheet: Sheet, part: Any) -> list[tuple[str, str]]:
        """What is typed in a box: a new value, the edges of its field, and the examples of the rules its page runs."""
        if part not in self.tried:
            bound = part.of[0]
            asked = bound.of[0] if isinstance(bound, words.Held) else bound
            found = [("a value", self.pick.fresh(asked)), ("nothing", "")]
            found += [(why, value) for why, value in self.pick.values("typed", words.From("held", of=asked))]
            found += [(f"like {one!r}", one) for one in examples(sheet)]
            out: dict[str, str] = {}
            for why, value in found:
                if isinstance(value, (str, int, float)) and not isinstance(value, bool) and not set(str(value)) & set("\r\n"):
                    out.setdefault(str(value), why)
            self.tried[part] = [(why, value) for value, why in out.items()]
        return self.tried[part]

    def step(self, sheet: Sheet, entry: Any, sends: dict[str, Any], event: Event, done: list[str]) -> list[Difference]:
        """Does one thing on the page and on the app, and compares while the app waits and once it has settled."""
        sent, focus = len(self.memory.sent), None if event.what == OPEN else sheet.focus
        here = None if event.what == OPEN else self.where(sheet, event)
        if here:
            event = replace(event, row=here[0].row)
        elif event.what != OPEN:
            raise Unsaid(f"a step on {type(event.part).__name__}, which is not on the page any more")
        self.happen(sheet, entry, sends, event)
        done.append(told(event, here[0] if here else None, sheet))
        meanwhile = lines(sheet) if sheet.waiting else None
        sheet.finish()
        calls = self.memory.sent[sent:]
        refuse_unknown(calls, self.outside)
        held = bool(self.outside and meanwhile and any(not is_flag(call.move) for call in calls))
        if self.outside:
            self.outside.tell(calls, held=held)
        if here:
            self.window.use(event.what, *here, event.value)
        else:
            self.window.open(NOWHERE if entry.address == "anything else" else sheet.address)
        if held and self.outside:
            found = self.compared(meanwhile or [])
            self.pictured(sheet, entry, meanwhile or [], [*done, "while it waits"], found)
            self.outside.release()
            if found:
                done.append("while it waits")
                return found + self.outside.held(calls, self.memory)
        found = self.compared(lines(sheet), sheet, moved=sheet.focus is not focus)
        self.pictured(sheet, entry, lines(sheet), done, found)
        return found + (self.outside.held(calls, self.memory) if self.outside else [])

    def pictured(self, sheet: Sheet, entry: Any, shown: list[Line], done: list[str], found: list[Difference]) -> None:
        if self.camera and not found and sheet.entry is entry:
            self.camera.take(entry, shown, done)

    def where(self, sheet: Sheet, event: Event) -> tuple[Line, int, int] | None:
        """The line an event is for, which one it is among those a person would call the same, and how many lie behind it."""
        now = lines(sheet)
        mine = [line for line in now if line.part is event.part and not line.off]
        line = next((one for one in mine if key_of(one.row) == key_of(event.row)), mine[0] if mine else None)
        if line is None:
            return None
        same = [one for one in now if (one.role, one.text) == (line.role, line.text)]
        level = [one for one in same if one.over is line.over]
        nth = next(at for at, one in enumerate(level) if one is line)
        return replace(line, text=self.memory.draws.own(line.text)), nth, len(same) - len(level) if line.over else 0

    def compared(self, says: list[Line], sheet: Sheet | None = None, *, moved: bool = False) -> list[Difference]:
        """What differs once the page has had time to settle. What differed before is not waited for again."""
        draws, found, began = self.memory.draws, list[Difference](), time.monotonic()
        for shown in until(self.window, SETTLES):
            before = draws.mark()
            found = self.read(says, shown.lines)
            found += self.around(shown, sheet, moved)
            if not found:
                return []
            draws.back(before)
            if self.known.issuperset(each.text for each in found) and time.monotonic() - began > SEEN_BEFORE:
                break
        self.known.update(each.text for each in found)
        return found

    def read(self, says: list[Line], shown: list[Line]) -> list[Difference]:
        """Compares what lies over the page alone when both have it. An app may also draw it at the end of the page."""
        draws, over = self.memory.draws, [line for line in says if line.over]
        if over and any(line.over for line in shown):
            return differ(together(on_top(says)), together(on_top(shown)), draws)
        before = draws.mark()
        found = differ(together(says), together(shown), draws)
        if found and over:
            draws.back(before)
            found = differ(together([*(line for line in says if not line.over), *over]), together(shown), draws)
        return found

    def around(self, shown: Shown, sheet: Sheet | None, moved: bool) -> Iterator[Difference]:
        if sheet is None:
            return
        address = NOWHERE if sheet.entry.address == "anything else" else sheet.address
        if fitted(address, shown.address, self.memory.draws) is None:
            yield Difference(f"address: the book says {address}, the app is at {shown.address}")
        head = getattr(sheet.entry, "head", None)
        named = head.k.get("title") if isinstance(head, words.Shows) else head
        title = str(sheet.value(named)) if named is not None else ""
        if fitted(title, shown.title, self.memory.draws) is None:
            yield Difference(f"tab: the book names it {title!r}, the app {shown.title!r}", gap=named is None)
        typed = shown.focus if shown.focus and shown.focus.role in TYPED else None
        mine = next((one for one in lines(sheet) if typed and (one.role, one.text) == (typed.role, typed.text)), None)
        if mine and fitted(mine.value or "", shown.typed or "", self.memory.draws) is None:
            yield Difference(f"{mine.role} {mine.text!r}: the book says it holds {brief(mine.value)}, the app {brief(shown.typed)}")
        if moved and sheet.focus:
            yield from focused(sheet, shown, self.memory.draws)


def others(kind: Any) -> list[tuple[Any, Any]]:
    return [(kind, answer) for answer in kind.answers if answer != usual(kind)]


def keys_of(sheet: Sheet, part: Any) -> set[str]:
    return {act.k["key"] for act in many(getattr(sheet.entry, "acts", None)) if act.of[0] is part and "key" in act.k}


def examples(sheet: Sheet) -> Iterator[str]:
    """What the examples of a rule of one input were given, for each rule that a core of the page uses."""
    for each in sheet.named.values():
        run: Any = getattr(each.of[0], "run", None) if isinstance(each, (words.Runs, words.Loads)) else None
        for name in run.__code__.co_names if run else ():
            for given, _ in getattr(run.__globals__.get(name), "examples", None) or ():
                if len(given) == 1 and isinstance(given[0], str):
                    yield given[0]


def focused(sheet: Sheet, shown: Shown, draws: Draws) -> Iterator[Difference]:
    part, row, select = sheet.focus or (None, None, None)
    line = next((one for one in lines(sheet) if one.part is part and key_of(one.row) == key_of(row)), None)
    if line is None:
        return
    at = shown.focus
    if at is None or at.role != line.role or fitted(line.text, at.text, draws) is None:
        yield Difference(f"focus: the book puts it on {line.role} {line.text!r}, the app on {at or 'nothing'}")
    elif shown.selected and select in ("all", "end"):
        (start, end), length = shown.selected, len(shown.typed or "")
        if (start, end) != ((0, length) if select == "all" else (length, length)):
            yield Difference(f"focus: the book selects {select}, the app letters {start} to {end} of {length}")


def told(event: Event, line: Line | None, sheet: Sheet) -> str:
    said = f"open {sheet.address}" if line is None else {
        "type": f"type {brief(event.value)} in {line.text!r}", "key": f"press {event.value} in {line.text!r}",
    }.get(event.what, f"press {line.role} {line.text!r}")
    return said + "".join(f", when {move.__name__} " + ("gets no answer" if answer is None else f"answers {answer}")
                          for move, answer in event.told.items())


def differ(says: list[Line], shown: list[Line], draws: Draws) -> list[Difference]:
    """Lines the page lacks, lines the book does not speak of, and lines in another state."""
    said_boxes = [line.text for line in shown if line.role in (*TYPED, "combobox", "slider", "checkbox")]
    longest = [[0] * (len(shown) + 1) for _ in range(len(says) + 1)]
    alike = [[same(one, other, said_boxes, draws) for other in shown] for one in says]
    for i in reversed(range(len(says))):
        for j in reversed(range(len(shown))):
            longest[i][j] = longest[i + 1][j + 1] + 1 if alike[i][j] else max(longest[i + 1][j], longest[i][j + 1])
    out, i, j = list[Difference](), 0, 0
    while i < len(says) or j < len(shown):
        if i < len(says) and j < len(shown) and alike[i][j]:
            out += state(says[i], shown[j], said_boxes, draws)
            i, j = i + 1, j + 1
        elif j == len(shown) or (i < len(says) and longest[i + 1][j] >= longest[i][j + 1]):
            out.append(Difference(f"{says[i].role}: the page does not show {says[i]}"))
            i += 1
        else:
            if shown[j].role != WORDS or not is_label(shown[j].text, said_boxes):
                out.append(Difference(f"{shown[j].role}: the page shows {shown[j]}, and the book does not say it", gap=True))
            j += 1
    return out


def is_label(text: str, boxes: list[str]) -> bool:
    return squeezed(text) in map(squeezed, boxes)


def squeezed(text: str) -> str:
    return UNSEEN.sub("", DROPPED.sub("", text))


def spaced(text: str | None) -> str:
    """A text as a snapshot of the page gives it, which keeps one space where several stand."""
    return UNSEEN.sub(" ", DROPPED.sub("", text or "")).strip()


def readings(line: Line, boxes: list[str]) -> list[str]:
    """The text of a line, also without the visible name of a box that stands against it."""
    text = squeezed(line.text)
    if line.role != WORDS:
        return [text]
    names = [squeezed(name) for name in boxes if name]
    return [text, *(text.removesuffix(name) for name in names), *(text.removeprefix(name) for name in names)]


def learned(one: Line, other: Line, boxes: list[str], draws: Draws) -> dict[str, str] | None:
    return next((got for text in readings(other, boxes) if (got := fitted(squeezed(one.text), text, draws)) is not None), None)


def same(one: Line, other: Line, boxes: list[str], draws: Draws) -> bool:
    return one.role == other.role and learned(one, other, boxes, draws) is not None


def state(one: Line, other: Line, boxes: list[str], draws: Draws) -> Iterator[Difference]:
    got = learned(one, other, boxes, draws) or {}
    if one.role in TYPED or one.role in ("combobox", "slider"):
        held = fitted(spaced(one.value), spaced(other.value), draws)
        if held is None:
            yield Difference(f"{one.role} {one.text!r}: the book says it holds {brief(one.value)}, the app {brief(other.value)}")
        got |= held or {}
    if one.off is not other.off:
        yield Difference(f"{one.role} {one.text!r}: the book says it is {'off' if one.off else 'on'}, the app has it otherwise")
    if one.on is not other.on:
        yield Difference(f"{one.role} {one.text!r}: the book says it is {'set' if one.on else 'not set'}, the app has it otherwise")
    for made, own in got.items():
        draws.bind(made, own)
