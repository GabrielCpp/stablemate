"""What a desktop play needs from the machine around the window. Each system fills it in a module of its own, which this
one never imports."""

from __future__ import annotations

import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import IO, Any, Callable, Mapping

from ostler.book.errors import BookError

CLIPBOARD_SECONDS = 20
UNWATCHED = "this system cannot tell which address an app opens: name it in Unseen with kind=\"device\""
HELPER = Path(__file__).parent.parent / "desktophelper" / "helper.py"


class Session(ABC):
    """The display, the keyboard, the accessibility connection and the secret store one play gives its app.

    `root` is the play's own folder, `log` opens a log in it and `until` waits on a condition read from the session."""

    service = ""
    reads_disabled_fields = True
    copies: tuple[str, ...] = ()
    pastes: tuple[str, ...] = ()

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

    def lock_secrets(self) -> None:
        """Makes every try of the app to read, save or remove a secret fail, until the secrets are opened again after a close."""
        raise BookError("this system's store cannot be locked for one app")

    def opened(self) -> list[str]:
        """Each web address the app handed to the system's browser since the last `forget_opened`. None of them opens."""
        raise BookError(UNWATCHED)

    def forget_opened(self) -> None:
        """Drops the addresses kept so far."""
        raise BookError(UNWATCHED)

    @abstractmethod
    def filmed(self) -> list[str]:
        """The arguments that make ffmpeg read the display."""

    pointerless: tuple[str, ...] = ()
    """What tells ffmpeg to leave the pointer out of a still."""

    def still(self, kept: str) -> list[str]:
        """The command that keeps one frame of the display, or nothing where ffmpeg takes it beside the film."""
        return []

    def copy(self, text: str) -> None:
        """Puts `text` on the clipboard the app reads."""
        self.clipboard(self.copies, input=text, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def copied(self) -> str:
        """The text the clipboard holds, or nothing."""
        return self.clipboard(self.pastes, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout or ""

    def clipboard(self, command: tuple[str, ...], **given: Any) -> subprocess.CompletedProcess[str]:
        if shutil.which(command[0]) is None:
            raise BookError(f"a play that reads or fills the clipboard needs {command[0]}, and this machine lacks it")
        return subprocess.run(command, env=self.env, encoding="utf-8", check=False, timeout=CLIPBOARD_SECONDS, **given)

    def close(self) -> None:
        """Takes down what `open` brought up."""

    def helper(self) -> list[str]:
        """The program that reads and drives the window."""
        return [sys.executable, "-X", "utf8", str(HELPER)]
