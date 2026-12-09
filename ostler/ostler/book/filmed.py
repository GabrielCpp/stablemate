"""What a run asks of a surface that films its play: where the film is now, and a frame of a failing step."""

from __future__ import annotations

from typing import Callable, cast

from ostler.book.surface import Surface


def offset(surface: Surface) -> float | None:
    ask = getattr(surface, "offset", None)
    return cast(Callable[[], float | None], ask)() if callable(ask) else None


def screenshot(surface: Surface) -> str:
    shoot = getattr(surface, "screenshot", None)
    return cast(Callable[[], str], shoot)() if callable(shoot) else ""
