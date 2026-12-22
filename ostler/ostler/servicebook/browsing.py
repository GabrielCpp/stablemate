"""One person's browser, and waiting on its page while it works."""

from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.surfaces import Viewport


@dataclass
class Open:
    """One person's browser: the page it shows and what that page asked for."""

    context: Any
    page: Any
    screen: type[words.Screen] | None = None
    used: list[Any] = field(default_factory=list)
    answers: list[Any] = field(default_factory=list)
    asked: list[tuple[str, str]] = field(default_factory=list)
    viewport: Viewport | None = None
    email: str | None = None
    passed: tuple[type[words.Screen], ...] = ()


def browsing(window: Any, seconds: float, step: float = 0.1) -> Iterator[None]:
    """Tries again until `seconds` have passed, letting the browser deliver its events between tries."""
    end = time.monotonic() + seconds
    yield
    while time.monotonic() < end:
        window.page.wait_for_timeout(step * 1000)
        yield
