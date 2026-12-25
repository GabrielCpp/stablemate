"""What stands on a page, line by line, in the order a person reads it."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any

from ostler import words
from ostler.layered.links import many
from ostler.layered.play.draws import ANYTHING, Unsaid
from ostler.layered.play.page import Sheet
from ostler.layered.play.showing import as_text, freed

WORDS = "text"
ROLES = {
    words.Heading: "heading", words.Text: WORDS, words.Paragraph: WORDS, words.Badge: WORDS, words.Note: WORDS,
    words.Alert: "alert", words.Status: "status", words.Button: "button", words.Link: "link", words.TextBox: "textbox",
    words.TextArea: "textbox", words.Check: "checkbox", words.Pick: "combobox", words.Slider: "slider",
    words.Picture: "img", words.Icon: "img", words.Progress: "progressbar",
}
BOXES = (words.TextBox, words.TextArea, words.Pick, words.Slider)
KINDS = {"number": "spinbutton", "search": "searchbox"}


@dataclass(frozen=True)
class Line:
    """One thing on a page. `value` is what a box holds, `on` whether a check is set, and `over` the dialog or menu it stands in."""

    role: str
    text: str
    value: str | None = None
    off: bool = False
    on: bool | None = None
    part: Any = None
    row: Any = None
    over: Any = None

    def __str__(self) -> str:
        told = f"{self.role} {self.text!r}" if self.role != WORDS else f"the words {self.text!r}"
        return told + (f" holding {self.value!r}" if self.value else "") + (", off" if self.off else "") + (
            "" if self.on is None else ", set" if self.on else ", not set")


def lines(sheet: Sheet) -> list[Line]:
    layout = getattr(sheet.entry, "layout", None)
    if layout is None:
        raise Unsaid(f"the layout of {sheet.entry.__name__}")
    return list(_drawn(sheet, layout, None))


def _drawn(sheet: Sheet, part: Any, item: Any) -> Iterator[Line]:
    if isinstance(part, (tuple, list)):
        for each in part:
            yield from _drawn(sheet, each, item)
        return
    if isinstance(part, words.Space):
        return
    if isinstance(part, str):
        yield Line(WORDS, sheet.value(part, item), part=part)
        return
    if part.k.get("when") is not None and not sheet.value(part.k["when"], item):
        return
    if isinstance(part, words.When):
        yield from _drawn(sheet, part.of[1:] if sheet.value(part.of[0], item) else many(part.k.get("otherwise")), item)
    elif isinstance(part, words.Each):
        yield from _each(sheet, part)
    elif isinstance(part, words.Table):
        yield from _table(sheet, part)
    elif isinstance(part, (words.Column, words.Row, words.Grid, words.Group, words.Line)):
        yield from _drawn(sheet, part.of, item)
    elif isinstance(part, words.Over):
        yield from (replace(line, over=line.over or part) for line in _drawn(sheet, part.of, item))
    elif type(part) in ROLES:
        yield from _line(sheet, part, item)
    else:
        raise Unsaid(f"a page that shows {type(part).__name__}")


def _each(sheet: Sheet, part: Any) -> Iterator[Line]:
    rows = sheet.rows(part.of[0])
    for row in rows:
        yield from _drawn(sheet, part.of[1:], row)
    if not rows:
        yield from _drawn(sheet, many(part.k.get("empty")), None)


def _table(sheet: Sheet, part: Any) -> Iterator[Line]:
    columns = part.k.get("columns")
    if not isinstance(columns, dict):
        raise Unsaid("a table whose columns have no headings")
    rows = sheet.rows(part.of[0])
    if not rows and part.k.get("empty") is not None:
        yield from _drawn(sheet, many(part.k["empty"]), None)
        return
    yield from (Line(WORDS, sheet.value(heading)) for heading in columns)
    for row in rows:
        yield from _drawn(sheet, tuple(columns.values()), row)


def _line(sheet: Sheet, part: Any, item: Any) -> Iterator[Line]:
    try:
        line = _made(sheet, part, item)
        yield replace(line, text=line.text if part.k.get("name") else ANYTHING, value=line.value and ANYTHING) if loose(sheet, part) else line
    except Unsaid:
        if all(each in sheet.ends for each in sheet.named.values() if isinstance(each, words.Loads)):
            raise


def loose(sheet: Sheet, part: Any) -> bool:
    """Whether the page lets what a part shows differ: the part itself is freed, or the field it shows."""
    shown = part.of[0] if part.of else None
    named = shown.__dict__.get("name") if isinstance(shown, words.Field) else None
    return any(name == named or sheet.named.get(name) is part for name in freed(sheet.entry))


def _made(sheet: Sheet, part: Any, item: Any) -> Line:
    role = part.k.get("role") or ROLES[type(part)]
    if part.k.get("goes") is not None and role == WORDS:
        role = "link"
    role = KINDS.get(part.k.get("kind"), role) if role == "textbox" else role
    off = bool(sheet.value(part.k["off"], item)) if part.k.get("off") is not None else False
    bound = part.of[0] if part.of else None
    named = part.k.get("name")
    if isinstance(part, words.Check):
        return Line(role, _words(sheet, part, named, item), off=off, on=bool(sheet.value(bound, item)), part=part, row=item)
    if isinstance(part, BOXES):
        value = as_text(sheet.value(bound, item)) if bound is not None else ""
        return Line(role, _words(sheet, part, named, item), value, off, part=part, row=item)
    shown = named if named is not None and role != WORDS else bound if bound is not None else part.k.get("text")
    on = bool(sheet.value(part.k.get("current", False), item)) if role in ("tab", "switch", "radio") else None
    return Line(role, _words(sheet, part, shown, item), off=off, on=on, part=part, row=item)


def _words(sheet: Sheet, part: Any, shown: Any, item: Any) -> str:
    if shown is None:
        raise Unsaid(f"the words of a {type(part).__name__}")
    value = sheet.value(shown, item)
    written = part.k.get("written")
    return as_text(written(value) if written is not None and shown is not part.k.get("name") else value)


def on_top(found: list[Line]) -> list[Line]:
    """The lines of the last dialog or menu to open, or every line when none lies over the page."""
    last = next((line.over for line in reversed(found) if line.over), None)
    return [line for line in found if line.over is last]


def together(found: list[Line]) -> list[Line]:
    """Words that stand beside each other are read as one text, however the page cuts them."""
    out: list[Line] = []
    for line in found:
        if line.role not in ("heading", "img") and line.role != "link" and not line.text.strip() and line.part is None:
            continue
        if line.role == WORDS and not line.text.strip():
            continue
        if out and line.role == WORDS == out[-1].role:
            out[-1] = replace(out[-1], text=f"{out[-1].text} {line.text}", part=None, row=None)
        else:
            out.append(line)
    return out
