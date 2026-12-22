"""What a person does to a page in a browser: type or paste into a field, choose in a list, press a control or a key."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.clipboard import put
from ostler.servicebook.framing import named
from ostler.servicebook.gestures import Box, Hover, Upload
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import pattern
from ostler.servicebook.seen import acts

TYPED = ("textbox", "searchbox", "spinbutton", "slider")
PICKED = "combobox"
CHOSEN = ("radiogroup", "listbox")
NATIVE = "each => each.tagName"
TAKES_FILES = "each => each.tagName === 'INPUT' && each.type === 'file'"


def act(page: Any, of: type[words.Interaction], email: Any, sends: Mapping[str, Any]) -> None:
    """Does what the interaction says, in its order. A key goes to what holds the focus, as a keyboard's does."""
    for each in acts(of):
        if isinstance(each, Box):
            continue
        if isinstance(each, Press):
            page.keyboard.press(each.in_browser)
            continue
        part = named(each.part if isinstance(each, (Hover, Paste)) else each, email, sends)
        found = page.get_by_role(part.role, name=pattern(part.called or "") or part.called, exact=True)
        if isinstance(each, Hover):
            found.hover()
        elif isinstance(each, Paste):
            put(page, str(sends[part.name]), each.html)
            found.focus()
            page.keyboard.press("ControlOrMeta+v")
        elif part.name in sends:
            give(page, found, part.role, sends[part.name])
        elif part.role in (*TYPED, *CHOSEN):
            raise BookError(f"{of.__name__} acts on the {part.role} {part.name}, and the step sends no {part.name}")
        else:
            found.click()


def give(page: Any, found: Any, role: str, value: Any) -> None:
    """Gives a control the value a step sends it, in the way that kind of control takes one."""
    if role in TYPED:
        found.fill(str(value))
    elif role in (PICKED, "listbox"):
        pick(page, found, role, str(value))
    elif role == "radiogroup":
        found.get_by_role("radio", name=str(value), exact=True).click()
    elif isinstance(value, Upload):
        hand_over(page, found, value)
    elif isinstance(value, bool) and role in ("checkbox", "switch"):
        found.set_checked(value)
    else:
        found.click()


def pick(page: Any, found: Any, role: str, value: str) -> None:
    """Picks the entry a person reads as `value`, in the browser's own select or in a list the app draws."""
    kind = found.evaluate(NATIVE)
    if kind == "SELECT":
        found.select_option(label=value)
        return
    if role == PICKED:
        if kind == "INPUT":
            found.fill(value)
        else:
            found.click()
    within = found if role == "listbox" else page
    within.get_by_role("option", name=value, exact=True).click()


def hand_over(page: Any, found: Any, file: Upload) -> None:
    """Hands a file to the field that takes it, or to the one a button opens."""
    if found.evaluate(TAKES_FILES):
        found.set_input_files(file.in_browser)
        return
    with page.expect_file_chooser() as chooser:
        found.click()
    chooser.value.set_files(file.in_browser)
