"""What a person does beyond a click, a key or typing: rest the pointer, drag, click beside, go back, pull a list down, answer a box, hand over a file."""

from __future__ import annotations

import json
import mimetypes
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

CONTROLS = frozenset({
    "button", "checkbox", "combobox", "link", "listbox", "menuitem", "menuitemcheckbox", "menuitemradio", "radio",
    "radiogroup", "searchbox", "slider", "spinbutton", "switch", "tab", "textbox",
})
ACTED_ON = CONTROLS | {"cell", "gridcell", "heading", "img", "listitem", "option", "row", "rowheader", "treeitem"}

MOST_BYTES = 40_000_000


class Hover:
    """Rests the pointer on a control or a plain text, which is how its hint shows: `Hover(Page.help)`."""

    def __init__(self, part: Any) -> None:
        self.part = part


class Drag:
    """Takes hold of one part and lets it go on the middle of another: `Drag(Page.card, onto=Page.column)`."""

    def __init__(self, part: Any, onto: Any) -> None:
        self.part, self.onto = part, onto


class Drop:
    """Lets go of a file from the person's own folders over a part: `Drop(Dialog.hint)`. The step sends the file under the part's name."""

    def __init__(self, part: Any) -> None:
        self.part = part


class Outside:
    """Clicks beside a part, which is how a person closes what stands open: `Outside(Page.menu)`."""

    def __init__(self, part: Any) -> None:
        self.part = part


class Back:
    """Goes back to the page before, with the browser's own button or the phone's."""


class Pull:
    """Pulls the content of a phone's screen down past its top, which is how a person asks for it again."""


class Box:
    """A box the browser draws itself, by the text it shows. A blank in the text is written as in a part's name."""

    def __init__(self, text: str) -> None:
        self.text = text


class Accept(Box):
    """Answers OK to the box the act before it opens: `Accept("Delete {name}?")`."""


class Dismiss(Box):
    """Answers Cancel to the box the act before it opens."""


class Upload:
    """A file a step sends to a control that takes one: its name, and its text, its bytes or what its JSON holds."""

    def __init__(self, name: str, holds: Any) -> None:
        self.name, self.holds = name, holds

    @property
    def in_browser(self) -> dict[str, Any]:
        held = self.holds if isinstance(self.holds, (str, bytes)) else json.dumps(self.holds)
        return {"name": self.name, "mimeType": mimetypes.guess_type(self.name)[0] or "application/octet-stream",
                "buffer": held.encode() if isinstance(held, str) else held}

    @contextmanager
    def handed(self) -> Iterator[Any]:
        """What a browser takes it as: the bytes themselves, or the path of a file for as long as it reads one that is too large."""
        given = self.in_browser
        if len(given["buffer"]) <= MOST_BYTES:
            yield given
            return
        with TemporaryDirectory() as folder:
            path = Path(folder) / self.name
            path.write_bytes(given["buffer"])
            yield path
