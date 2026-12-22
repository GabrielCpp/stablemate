"""What a person does to a page in a browser: type or paste into a field, pick in a list, press a control or a key."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.clipboard import put
from ostler.servicebook.framing import named
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.naming import pattern
from ostler.servicebook.outcomes import acts

TYPED = ("textbox", "searchbox", "spinbutton")
PICKED = "combobox"
NATIVE = "each => each.tagName"


def act(page: Any, of: type[words.Interaction], email: Any, sends: Mapping[str, Any]) -> None:
    """Does what the interaction says, in its order. A key goes to what holds the focus, as a keyboard's does."""
    for each in acts(of):
        if isinstance(each, Press):
            page.keyboard.press(each.in_browser)
            continue
        part = named(each.part if isinstance(each, Paste) else each, email, sends)
        found = page.get_by_role(part.role, name=pattern(part.called or "") or part.called, exact=True)
        if isinstance(each, Paste):
            put(page, str(sends[part.name]), each.html)
            found.focus()
            page.keyboard.press("ControlOrMeta+v")
        elif part.role in TYPED:
            found.fill(str(sends[part.name]))
        elif part.role == PICKED and part.name in sends:
            pick(page, found, str(sends[part.name]))
        else:
            found.click()


def pick(page: Any, found: Any, value: str) -> None:
    """Picks the entry a person reads as `value`, in the browser's own select or in a list the app draws."""
    kind = found.evaluate(NATIVE)
    if kind == "SELECT":
        found.select_option(label=value)
        return
    if kind == "INPUT":
        found.fill(value)
    else:
        found.click()
    page.get_by_role("option", name=value, exact=True).click()
