"""The argv template of a command: the words sent as they are, and the tokens that read an argument by name."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, cast


@dataclass(frozen=True)
class Flag:
    """`--name value` when the argument is set. A list argument repeats the flag
    once per item. `fmt` shapes the value, such as `dir={}` for `--param dir=x`."""

    flag: str
    arg: str
    fmt: str = "{}"

    def render(self, value: object) -> list[str]:
        if value is None:
            return []
        items = value if isinstance(value, (list, tuple)) else [value]
        return [word for item in cast("list[object]", items) for word in (self.flag, self.fmt.format(_text(item)))]

    def describe(self) -> str:
        return f"{self.flag} {self.fmt.format('{' + self.arg + '}')}"


@dataclass(frozen=True)
class Switch:
    """`--name` when the argument is true."""

    flag: str
    arg: str

    def render(self, value: object) -> list[str]:
        return [self.flag] if value is True else []

    def describe(self) -> str:
        return f"[{self.flag}]"


@dataclass(frozen=True)
class Positional:
    """The argument's value as a word of its own."""

    arg: str

    def render(self, value: object) -> list[str]:
        return [] if value is None else [_text(value)]

    def describe(self) -> str:
        return "{" + self.arg + "}"


Token = str | Flag | Switch | Positional


def _text(value: object) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def words(template: tuple[Token, ...], values: Mapping[str, Any], unknown: str = "") -> list[str]:
    """The template filled from the arguments, with an `unknown` flag typed where the command's own arguments begin."""
    opening = next((k for k, token in enumerate(template) if not isinstance(token, str)), len(template))
    filled = [[token] if isinstance(token, str) else token.render(values.get(token.arg)) for token in template]
    if unknown:
        filled.insert(opening, [unknown])
    return [word for token in filled for word in token]
