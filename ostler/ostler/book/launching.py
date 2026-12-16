"""How a book's browser starts: on the shared browser, or on its own when it reaches the app by other addresses."""

from __future__ import annotations

import linecache
import os
import sys
from typing import Any, Mapping
from urllib.parse import urlsplit

from ostler.book.errors import BookError
from ostler.qa.harness_host import load_harness_module


def known_callers() -> None:
    """Every frame below this call whose file is on no disk, such as `<frozen runpy>` under `python -m`, put in
    `linecache`. Playwright's sync API calls `inspect.stack` on every browser call, and `inspect` scans all of
    `sys.modules` for each frame it cannot place, so two such frames made each call several times slower."""
    frame = sys._getframe(1)
    while frame is not None:
        name = frame.f_code.co_filename
        if name not in linecache.cache and not os.path.exists(name):
            linecache.cache[name] = (0, None, [], name)
        frame = frame.f_back


def resolving(built_for: Mapping[str, str]) -> str:
    """The browser's own name table: each address the app was built for, and where it answers."""
    return ", ".join(f"MAP {_place(built)} {_place(answers)}" for built, answers in built_for.items())


def launched(playwright: Any, headless: bool, rules: str) -> Any:
    """The browser a book drives. The shared one resolves names for every book, so a browser with addresses of its
    own to resolve is launched apart."""
    shared = load_harness_module("ostler_qa_shared_browser").connect(playwright) if headless and not rules else None
    if shared is not None:
        return shared
    return playwright.chromium.launch(headless=headless, handle_sigint=False,
                                      args=[f"--host-resolver-rules={rules}"] if rules else [])


def _place(address: str) -> str:
    parts = urlsplit(address)
    if not parts.hostname:
        raise BookError(f"built_for maps a full address to another, such as http://localhost:5173, not {address!r}")
    return f"{parts.hostname}:{parts.port or (443 if parts.scheme == 'https' else 80)}"
