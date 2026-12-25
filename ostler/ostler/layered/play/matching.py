"""Holds what the app shows against what the book says, and learns the values the app drew."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, NamedTuple

from ostler.layered.play.draws import ANYTHING, Draws, moment_of

CLOCKS_APART = timedelta(minutes=2)


class Difference(NamedTuple):
    """One thing the app shows otherwise. A gap is a thing the book does not speak of."""

    text: str
    gap: bool = False


def fitted(expected: str, shown: str, draws: Draws) -> dict[str, str] | None:
    """What the app drew inside a text, or None when the text differs around it."""
    drawn = draws.inside(expected)
    if not drawn and ANYTHING not in expected:
        return {} if expected == shown else None
    whatever = ".*" if expected.strip() == ANYTHING else r"[^\n]*"
    names = {made: f"drawn{at}" for at, made in enumerate(drawn)}
    pattern, met = "", set[str]()
    for piece in re.split("(" + "|".join(map(re.escape, [*drawn, ANYTHING])) + ")", expected):
        if piece == ANYTHING:
            pattern += whatever
        elif piece not in names:
            pattern += re.escape(piece)
        elif piece in draws.bound:
            pattern += re.escape(draws.bound[piece])
        elif piece in met:
            pattern += f"(?P={names[piece]})"
        else:
            pattern += f"(?P<{names[piece]}>{draws.forms[piece]})"
            met.add(piece)
    found = re.fullmatch(pattern, shown, re.DOTALL)
    if not found:
        return None
    out = {made: found[names[made]] for made in met}
    return None if any(far(made, own) for made, own in out.items()) else out


def far(made: str, own: str) -> bool:
    one, other = moment_of(made), moment_of(own)
    return bool(one and other and abs(one - other) > CLOCKS_APART)


def differences(expected: Any, shown: Any, draws: Draws, at: str = "") -> list[Difference]:
    """Each value that differs, by its path. A value the app drew is learned on the way."""
    where = at or "the answer"
    if expected == ANYTHING:
        return []
    if isinstance(expected, dict):
        if not isinstance(shown, dict):
            return [Difference(f"{where}: the book says an object, the app gave {brief(shown)}")]
        out = [Difference(f"{where}: `{name}` is missing") for name in expected if name not in shown]
        out += [
            Difference(f"{where}: the app gives `{name}`, {brief(shown[name])}, and the book does not say it", gap=True)
            for name in shown
            if name not in expected
        ]
        for name in expected:
            if name in shown:
                out += differences(expected[name], shown[name], draws, f"{at}.{name}" if at else name)
        return out
    if isinstance(expected, list):
        if not isinstance(shown, list):
            return [Difference(f"{where}: the book says a list, the app gave {brief(shown)}")]
        out = [] if len(expected) == len(shown) else [
            Difference(f"{where}: the book says {len(expected)} items, the app gave {len(shown)}")
        ]
        for number, (one, other) in enumerate(zip(expected, shown, strict=False)):
            out += differences(one, other, draws, f"{at}[{number}]")
        return out
    if isinstance(expected, str) and isinstance(shown, str):
        learned = fitted(expected, shown, draws)
    elif type(expected) is int and type(shown) is int:
        learned = fitted(str(expected), str(shown), draws)
    else:
        learned = {} if expected == shown and isinstance(expected, bool) == isinstance(shown, bool) else None
    if learned is None:
        return [Difference(f"{where}: the book says {brief(expected)}, the app gave {brief(shown)}")]
    stale = {own: earlier for made, own in learned.items() if made not in draws.bound and (earlier := draws.before(made, own))}
    for made, own in learned.items():
        draws.bind(made, own)
    return [Difference(f"{where}: the book says each one is greater than the last, and {own} came after {earlier}") for own, earlier in stale.items()]


def lined_up(expected: Any, shown: Any, draws: Draws) -> None:
    """Learns the drawn values of a list whose order is not known yet, one row of the app at a time."""
    if isinstance(expected, dict) and isinstance(shown, dict):
        for name in expected.keys() & shown.keys():
            lined_up(expected[name], shown[name], draws)
    if not (isinstance(expected, list) and isinstance(shown, list)):
        return
    left = list(expected)
    for row in shown:
        for candidate in left:
            before = draws.mark()
            if not differences(candidate, row, draws):
                left.remove(candidate)
                break
            draws.back(before)


def brief(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 120 else f"{text[:100]}... ({len(text)} long)"
