"""What a desktop play needs from the machine around the window. Each system fills it in a module of its own, which this
one never imports."""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import IO, Any, Callable, Mapping

HELPER = Path(__file__).parent.parent / "desktophelper" / "helper.py"


class Session(ABC):
    """The display, the keyboard, the accessibility connection and the secret store one play gives its app.

    `root` is the play's own folder, `log` opens a log in it and `until` waits on a condition read from the session."""

    service = ""
    reads_disabled_fields = True

    def __init__(self, root: Path, log: Callable[[str], IO[bytes]], until: Callable[[Callable[[], Any], str], Any],
                 keyring: bool = False, secrets: str = ""):
        self.root = root
        self.log = log
        self.until = until
        self.keyring = keyring
        self.secrets = secrets
        self.env: dict[str, str] = {}

    @abstractmethod
    def missing(self) -> list[str]:
        """What this machine lacks for a play, each named with what installs it or puts it right."""

    @abstractmethod
    def open(self) -> None:
        """Brings the session up and leaves in `env` the variables a program needs to reach it."""

    @abstractmethod
    def size(self) -> tuple[int, int]:
        """The width and height of the display."""

    @abstractmethod
    def folders(self, home: Path) -> Mapping[str, str]:
        """The variables that make an app keep its files under `home`."""

    @abstractmethod
    def open_secrets(self, home: Path) -> None:
        """Gives the app a place for its secrets that holds none."""

    @abstractmethod
    def close_secrets(self) -> None:
        """Forgets the secrets the app kept. Nothing happens when none were opened."""

    @abstractmethod
    def filmed(self) -> list[str]:
        """The arguments that make ffmpeg read the display."""

    def still(self, kept: str) -> list[str]:
        """The command that keeps one frame of the display, or nothing where ffmpeg takes it beside the film."""
        return []

    def close(self) -> None:
        """Takes down what `open` brought up."""

    def helper(self) -> list[str]:
        """The program that reads and drives the window."""
        return [sys.executable, "-X", "utf8", str(HELPER)]
