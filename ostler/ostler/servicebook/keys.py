"""What a person does with the keyboard beside typing: press a key, alone or held with others, or paste."""

from __future__ import annotations

from typing import Any

HELD = {"ctrl": "Control", "shift": "Shift", "alt": "Alt", "meta": "Meta"}
NAMED = {"Enter": "Return", "Escape": "Escape", "Tab": "Tab", "Space": "space", "Backspace": "BackSpace", "Delete": "Delete",
         "Home": "Home", "End": "End", "PageUp": "Page_Up", "PageDown": "Page_Down", "ArrowUp": "Up", "ArrowDown": "Down",
         "ArrowLeft": "Left", "ArrowRight": "Right", **{f"F{at}": f"F{at}" for at in range(1, 13)}}


class Press:
    """A key, named as a browser names it, with the keys held down before it: `Press("Enter")`, `Press("ctrl+k")`."""

    def __init__(self, combo: str) -> None:
        *held, key = combo.split("+")
        if not set(held) <= set(HELD) or not (key in NAMED or len(key) == 1):
            raise ValueError(f"Press({combo!r}) is one character or one of {', '.join(NAMED)}, after any of {', '.join(HELD)} and a +")
        self.held, self.key = tuple(held), key

    def __str__(self) -> str:
        return "+".join((*self.held, self.key))

    @property
    def in_browser(self) -> str:
        return "+".join((*(HELD[each] for each in self.held), self.key))

    @property
    def on_desktop(self) -> str:
        return "+".join((*("super" if each == "meta" else each for each in self.held), NAMED.get(self.key, self.key)))


class Paste:
    """The value a step sends under the part's name, pasted into it as plain text or as what a web page or a word processor copies."""

    def __init__(self, part: Any, *, html: bool = False) -> None:
        self.part, self.html = part, html

    def __str__(self) -> str:
        return f"paste into {self.part.name}"
