"""The desktop session of a Mac: the screen of the person signed in, with a keychain of the play's own."""

from __future__ import annotations

import os
import subprocess
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Mapping

from ostler.book.desktopsession.session import Session
from ostler.book.errors import BookError

SETTINGS = "System Settings > Privacy & Security"


class MacSession(Session):
    service = "the macOS accessibility service"
    copies, pastes = ("pbcopy",), ("pbpaste",)
    keychain: Path | None = None

    def missing(self) -> list[str]:
        if not (find_spec("ApplicationServices") and find_spec("Quartz")):
            return ["the macOS bindings (pip install ostler installs them on a Mac)"]
        quartz: Any = import_module("Quartz")
        signed_in = quartz.CGSessionCopyCurrentDictionary()
        if not signed_in or signed_in.get("CGSSessionScreenIsLocked"):
            return ["a screen to play on: sign in at the Mac and unlock its screen"]
        services: Any = import_module("ApplicationServices")
        if not services.AXIsProcessTrusted():
            return [f"leave to read other windows: allow the app you start the play from under {SETTINGS} > Accessibility"]
        return []

    def open(self) -> None:
        self.env = dict(os.environ)

    def size(self) -> tuple[int, int]:
        quartz: Any = import_module("Quartz")
        bounds = quartz.CGDisplayBounds(quartz.CGMainDisplayID())
        return round(bounds.size.width), round(bounds.size.height)

    def folders(self, home: Path) -> Mapping[str, str]:
        return {"HOME": str(home), "CFFIXED_USER_HOME": str(home)}

    def open_secrets(self, home: Path) -> None:
        if self.keychain is not None:
            return
        (home / "Library" / "Keychains").mkdir(parents=True, exist_ok=True)
        (home / "Library" / "Preferences").mkdir(parents=True, exist_ok=True)
        keychain = home / "Library" / "Keychains" / "login.keychain-db"
        for verb in (("create-keychain", "-p", "ostler"), ("list-keychains", "-d", "user", "-s"), ("default-keychain", "-d", "user", "-s"),
                     ("unlock-keychain", "-p", "ostler"), ("set-keychain-settings",)):
            done = subprocess.run(["security", *verb, str(keychain)], env={**self.env, **self.folders(home)}, capture_output=True, text=True,
                                  check=False, timeout=60)
            if done.returncode:
                raise BookError(f"the session's keychain did not start: {done.stderr.strip()}")
        self.keychain = keychain

    def close_secrets(self) -> None:
        keychain, self.keychain = self.keychain, None
        if keychain is not None:
            subprocess.run(["security", "delete-keychain", str(keychain)], env={**self.env, **self.folders(keychain.parents[2])},
                           capture_output=True, check=False, timeout=60)

    def filmed(self) -> list[str]:
        quartz: Any = import_module("Quartz")
        if not quartz.CGPreflightScreenCaptureAccess():
            raise BookError(f"a film needs leave to record the screen: allow the app you start the play from under {SETTINGS} > Screen Recording")
        return ["-f", "avfoundation", "-framerate", "10", "-i", "Capture screen 0:none"]

    def still(self, kept: str) -> list[str]:
        return ["screencapture", "-x", "-t", "png", kept]
