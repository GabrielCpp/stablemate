"""What a screen showed, in a book's role words, and how it is held to the states a case claims of its parts."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import yaml

from ostler.servicebook import words
from ostler.servicebook.gestures import Box as BrowserBox
from ostler.servicebook.gestures import CONTROLS, Back, Drag, Drop, Holding, Hover, Outside, Pull
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import EMAIL, goes_by
from ostler.servicebook.placing import Box, beneath, lies_in
from ostler.servicebook.states import Shows
from ostler.servicebook.values import Mismatch, short

ITEM = re.compile(r'^(?P<role>[a-z]+)(?: (?P<name>"(?:[^"\\]|\\.)*"))?(?P<states>(?: \[[^\]]*\])*)')
type Act = words.Part | Press | Paste | Hover | Holding | Drag | Drop | Outside | Back | Pull | BrowserBox
LABELS = ("text", "heading")
TYPED = ("textbox", "searchbox", "spinbutton")
FOCUSED = "focused"
BUSY = "busy"
CLAIMED = {"focus": FOCUSED, "checked": "checked", "disabled": "disabled", "expanded": "expanded", "selected": "selected",
           "pressed": "pressed", "invalid": "invalid", "busy": BUSY}


@dataclass
class Seen:
    role: str
    name: str
    inside: list[Seen] = field(default_factory=list)
    value: str = ""
    states: frozenset[str] = frozenset()
    unread: frozenset[str] = frozenset()
    box: Box | None = None
    path: tuple[int, ...] = ()
    reader: str | None = None
    id: str = ""
    hint: str | None = None

    def all(self) -> Iterator[Seen]:
        yield self
        for each in self.inside:
            yield from each.all()


class Sight:
    """The page as a scenario reads it: its rows by column, its controls by role and name, its words, the texts it saved."""

    def __init__(self, items: Sequence[Seen], saved: Sequence[str] = ()) -> None:
        self.items, self.saved = tuple(items), tuple(saved)

    @property
    def rows(self) -> list[dict[str, str]]:
        found: list[dict[str, str]] = []
        for table in (each for each in self.items if each.role in ("table", "grid", "treegrid")):
            inside = list(table.all())
            heads = [each.name for each in inside if each.role == "columnheader"]
            for row in (each for each in inside if each.role == "row"):
                cells = [each.name for each in row.inside if each.role in ("cell", "gridcell", "rowheader")]
                if cells:
                    found.append({head: cell for head, cell in zip(heads, cells, strict=False)})
        return found

    def has(self, role: str, name: str = "") -> bool:
        return any(each.role == role and (not name or each.name == name) for each in self.items)

    def value(self, role: str, name: str) -> str | None:
        """What a field holds now, or None when the page has no such field."""
        return next((each.value for each in self.items if each.role == role and each.name == name), None)

    def hint(self, role: str, name: str) -> str | None:
        """What a control says of itself beside its name, or None when the page has no such control."""
        found = next((each for each in self.items if each.role == role and each.name == name), None)
        if found is not None and found.hint is None:
            raise BookError(f'the page tells no hint of the {role} "{name}": rest the pointer on it with Hover and name the tooltip')
        return found.hint if found is not None else None

    def names(self, role: str) -> list[str]:
        """The name of every control of a role, in the order the page shows them."""
        return [each.name for each in self.items if each.role == role]

    @property
    def shared_ids(self) -> list[str]:
        """Each accessibility id that two or more controls of the window carry, then each control that takes an act and
        carries none. A program can tell none of them apart."""
        told = Counter(each.id for each in self.items if each.id)
        if not told:
            raise BookError("the page tells no accessibility id, so nothing says whether two controls share one")
        without = {f'no id: {each.role} "{each.name}"' for each in self.items if each.role in CONTROLS | {"option"} and not each.id}
        return [*sorted(each for each, times in told.items() if times > 1), *sorted(without)]

    @property
    def text(self) -> str:
        return "\n".join(dict.fromkeys(told for each in self.items for told in (each.name, each.value) if told))

    def __str__(self) -> str:
        return self.text




def read_snapshot(text: str) -> list[Seen]:
    return list(_seen(yaml.safe_load(text) or []))


def _seen(items: Any) -> Iterator[Seen]:
    for item in items if isinstance(items, list) else [items]:
        if isinstance(item, Mapping):
            for key, inside in item.items():
                told = _one(str(key))
                if told is None:
                    continue
                if isinstance(inside, list):
                    told.inside = list(_seen(inside))
                    if told.role in TYPED and [each.role for each in told.inside] == ["text"]:
                        told.value, told.inside = told.inside[0].value, []
                else:
                    told.value = str(inside)
                    if told.name and told.role not in TYPED:
                        told.inside = [Seen("text", told.value, value=told.value)]
                    told.name = told.name or told.value
                yield told
        else:
            told = _one(str(item))
            if told is not None:
                yield told


def _one(text: str) -> Seen | None:
    found = ITEM.match(text)
    if found is None:
        return None
    states = frozenset(each.strip("[]") for each in found["states"].split())
    return Seen(found["role"], json.loads(found["name"]) if found["name"] else "", states=states)


def marked(seen: list[Seen], found: list[Seen], state: str) -> list[Seen]:
    """The page as seen, with the part read first in `found` marked as in this state."""
    if found:
        for each in (one for item in seen for one in item.all()):
            if (each.role, each.name) == (found[0].role, found[0].name):
                each.states = each.states | {state}
    return seen


def read_by(seen: list[Seen], email: str | None) -> list[Seen]:
    """The page as seen, with the email of the person who reads it, which a part may name."""
    for each in seen:
        each.reader = email
    return seen


def part_shown(part: words.Part, seen: Seen) -> bool:
    called = part.called if part.called is None or seen.reader is None else part.called.replace(EMAIL, seen.reader)
    return seen.role == part.role and (called is None or goes_by(called, seen.name))


def placed(part: words.Part, seen: Sequence[Seen], among: Iterable[words.Part] = ()) -> list[Seen]:
    """What the page shows of a part. One the book puts inside another is read there, and what a part of `among` shows inside
    its own is no proof of a part that sits in none."""
    if part.inside is not None:
        return [each for holder in placed(part.inside, seen) for each in _held(holder, seen) if part_shown(part, each)]
    found = [each for each in seen if part_shown(part, each)]
    rivals = [each for each in among if each.inside is not None and each.role == part.role] if found else []
    taken = {id(each) for rival in rivals for each in placed(rival, seen)}
    return [each for each in found if id(each) not in taken]


def _held(holder: Seen, seen: Sequence[Seen]) -> list[Seen]:
    """What stands inside an element: by the page's tree, by where a window's own tree puts it, or by its place on a screen that tells no tree.
    There a label that holds nothing speaks for what lies under it."""
    if holder.inside or holder.box is None:
        return [each for each in holder.all() if each is not holder]
    if holder.path:
        return [each for each in seen if each is not holder and each.path[:len(holder.path)] == holder.path]
    boxed = [(each, each.box) for each in seen if each is not holder and each.box is not None]
    found = [each for each, box in boxed if lies_in(box, holder.box)]
    if found or holder.role not in LABELS:
        return found
    under = beneath(holder.box, [box for each, box in boxed if each.role in LABELS])
    return [each for each, box in boxed if lies_in(box, under)]


def stands_in(part: words.Part, among: Iterable[words.Part], seen: list[Seen]) -> bool:
    """Whether the page shows a part. What a narrower part of the same screen names is that part's and no proof of this one."""
    others = list(among)
    narrower = {id(found) for each in others if _narrower(each, part) for found in placed(each, seen, others)}
    return any(id(each) not in narrower for each in placed(part, seen, others))


def called(part: words.Part) -> str:
    """A part as a finding tells it."""
    told = part.role if part.called is None else f'{part.role} "{part.called}"'
    return told if part.inside is None else f"{told} inside {called(part.inside)}"


def _narrower(part: words.Part, than: words.Part) -> bool:
    if part.role != than.role or part.called is None or than.called is None:
        return False
    return goes_by(than.called, part.called) and not goes_by(part.called, than.called)


def hold_claims(case: Shows, due: list[words.Part], seen: list[Seen]) -> None:
    """Holds each part the case shows to the states it claims: a part it names is in the state, and every other is not.
    A part whose state the system tells nothing of fails a claim that names it and is left out of the rest."""
    for word, parts in case.claims.items():
        state = CLAIMED[word]
        for part in parts:
            if part not in due:
                raise BookError(f"{case} claims {part.name} {state} and does not show it")
        named = {id(each) for part in parts for each in placed(part, seen, due)}
        for part in sorted(due, key=lambda each: each not in parts):
            matches = [each for each in placed(part, seen, due) if part in parts or id(each) not in named]
            if not matches:
                continue
            told, wanted = called(part), part in parts
            if any(state in each.unread for each in matches):
                if wanted:
                    raise Mismatch(f"{told} {state}", f"the system's accessibility service carries no {state} state")
                continue
            has = any(state in each.states for each in matches)
            if wanted and not has:
                raise Mismatch(f"{told} {state}", f"showed it not {state}{_elsewhere(state, seen)}")
            if has and not wanted:
                raise Mismatch(f"{told} not {state}", f"showed it {state}")


def _elsewhere(state: str, seen: list[Seen]) -> str:
    """What holds the focus in the place of the part a case names."""
    if state != FOCUSED:
        return ""
    holder = next((each for each in seen if FOCUSED in each.states), None)
    return ", and nothing the page tells of focused" if holder is None else f', and {holder.role} "{holder.name}" focused'


def rows_shown(of: type[words.Screen], part: words.Part, seen: list[Seen], due: list[dict[str, Any]]) -> set[str]:
    """Holds a table's rows against the list they show, and says which columns it could not compare."""
    uncompared = set[str]()
    rows = [each for each in seen if each.role == part.role and any(cell.role != "columnheader" for cell in each.inside)]
    heads = [each.name for each in seen if each.role == "columnheader"]
    if len(rows) != len(due):
        raise Mismatch(f"shows {len(due)} rows, one for each of {part.lists}", f"showed {len(rows)}")
    for row, entry in zip(rows, due, strict=True):
        cells = [each.name for each in row.inside if each.role == "cell"]
        for head, cell in zip(heads, cells, strict=False):
            name = next((name for name in entry if name.lower().startswith(head.lower())), None)
            if name is None:
                uncompared.add(f"{of.__name__}: column {head} names no field of {part.lists}, its cells were not compared")
            elif not _same_cell(entry[name], cell):
                raise Mismatch(f"shows {name} {short(entry[name])}", f"showed {short(cell)}")
    return uncompared


def _same_cell(value: Any, cell: str) -> bool:
    if isinstance(value, str):
        return " ".join(value.split()) == cell
    try:
        return json.loads(cell) == value
    except ValueError:
        return False


def parts_of(shown: Shows, of: type[words.Screen | words.Frame]) -> list[words.Part]:
    """The parts a case shows, each with the parts inside it that it does not hide, and the ones it shows of the screen beneath."""
    given = [each for each in shown.given if isinstance(each, words.Part)]
    inside = {each.name for each in given}
    own = [each for each in of.parts().values() if each not in shown.hides]
    given = [each for each in given if each not in shown.hides]
    return [*(each for each in own if each in given or each.inside in given or each.inside in inside),
            *(each for each in given if each not in own)]


def acts(of: type[words.Interaction]) -> tuple[Act, ...]:
    """The parts, the keys and the browser's boxes an interaction acts with, in the order it acts."""
    return of.touches if isinstance(of.touches, tuple) else (of.touches,)


def touched(of: type[words.Interaction]) -> tuple[words.Part, ...]:
    return tuple(part for each in acts(of) for part in reached(each))


def reached(each: Act) -> tuple[words.Part, ...]:
    if isinstance(each, words.Part):
        return (each,)
    if isinstance(each, Drag):
        return (each.part, each.onto)
    return (each.part,) if isinstance(each, (Hover, Holding, Paste, Outside, Drop)) else ()
