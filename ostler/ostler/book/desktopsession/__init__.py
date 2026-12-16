"""The desktop session of the system ostler runs on."""

from __future__ import annotations

import sys
from importlib import import_module

from ostler.book.desktopsession.session import Session
from ostler.book.errors import Unhealthy

SYSTEMS = {"linux": ("linux", "LinuxSession"), "win32": ("windows", "WindowsSession"), "darwin": ("mac", "MacSession")}


def session_of(system: str = sys.platform) -> type[Session]:
    if system not in SYSTEMS:
        raise Unhealthy(f"a desktop book plays on Linux, Windows and macOS, and this machine runs {system}")
    module, name = SYSTEMS[system]
    return getattr(import_module(f"ostler.book.desktopsession.{module}"), name)
