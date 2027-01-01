"""What a run asks of a surface that films its play: where the film is now, and a frame of a failing step."""

from __future__ import annotations

import os
import re
from typing import Any, Callable, cast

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


def take_screenshot(page: Any, screenshot_dir: str | None, label: str) -> str:
    if page is None or screenshot_dir is None:
        return ""
    os.makedirs(screenshot_dir, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", label or "shot").strip("-._") or "shot"
    kept = os.path.join(screenshot_dir, f"{name}.png")
    try:
        page.screenshot(path=kept, full_page=True)
    except Exception:
        return ""
    return kept


def finish_recording(
    context: Any, page: Any, name: str, *, tracing: bool, trace_dir: str | None, video_dir: str | None,
) -> tuple[str, str]:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", name)
    last_trace = ""
    if tracing and trace_dir is not None:
        os.makedirs(trace_dir, exist_ok=True)
        trace_path = os.path.join(trace_dir, safe + ".zip")
        try:
            context.tracing.stop(path=trace_path)
            last_trace = trace_path
        except Exception:
            last_trace = ""
    kept = ""
    if video_dir is not None:
        video = page.video
        context.close()
        if video is not None:
            written = video.path()
            kept = os.path.join(video_dir, safe + ".webm")
            os.replace(written, kept)
    else:
        context.close()
    return kept, last_trace


def video_lines(results: list[Any], played: Any) -> list[str]:
    """Each failed step of a journey or cell that kept a video, with the video and the offset in it."""
    from ostler.qa.report import video_clock

    out: list[str] = []
    for result in results:
        for step in result.steps:
            if result.video and not step.ok:
                out.append(f"- {result.journey.title()}: {step.text}: {video_clock(step.at or 0.0)} of {result.video}" + (f", screenshot {step.shot}" if step.shot else ""))
    for cell in played.cells:
        if cell.video and not cell.ok:
            out.append(f"- {cell.text}: {video_clock(cell.at or 0.0)} of {cell.video}")
    return ["Videos"] + out if out else []
