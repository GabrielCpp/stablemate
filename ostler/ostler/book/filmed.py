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


def video_note(video: str, at: float | None, shot: str = "") -> str:
    """Where to look in the recording of a step: the file and the clock a player shows."""
    from ostler.qa.report import video_clock

    if not video:
        return ""
    return f"\n      video: {video}" + (f" at {video_clock(at)}" if at is not None else "") + (f"\n      screenshot: {shot}" if shot else "")
