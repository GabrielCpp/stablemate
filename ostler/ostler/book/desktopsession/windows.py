"""The desktop session of a Windows machine: the desktop of the person signed in, with its one store of secrets."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Mapping

from ostler.book.desktopsession.session import Session
from ostler.book.errors import BookError

READ_OBJECTS = 1
OBJECT_NAME = 2


class Credential(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.c_void_p),
                ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


def library(name: str) -> Any:
    return getattr(ctypes, "WinDLL")(name, use_last_error=True)


SHELL = ("powershell", "-NoProfile", "-Command")


class WindowsSession(Session):
    service = "UI Automation"
    copies = (*SHELL, "[Console]::InputEncoding = [Text.Encoding]::UTF8; Set-Clipboard -Value ([Console]::In.ReadToEnd())")
    pastes = (*SHELL, "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Clipboard -Raw")
    kept_apart = False

    def missing(self) -> list[str]:
        missing = [] if find_spec("comtypes") else ["comtypes (pip install ostler installs it on Windows)"]
        if not self.unlocked():
            missing.append("a desktop to play on: sign in at the machine, unlock its screen and start the play from there")
        return missing

    def unlocked(self) -> bool:
        user = library("user32")
        user.OpenInputDesktop.restype = wintypes.HANDLE
        user.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
        user.CloseDesktop.argtypes = [wintypes.HANDLE]
        number = wintypes.DWORD()
        library("kernel32").ProcessIdToSessionId(os.getpid(), ctypes.byref(number))
        desktop = user.OpenInputDesktop(0, False, READ_OBJECTS)
        if not desktop:
            return False
        name = ctypes.create_unicode_buffer(256)
        user.GetUserObjectInformationW(desktop, OBJECT_NAME, name, ctypes.sizeof(name), None)
        user.CloseDesktop(desktop)
        return number.value != 0 and name.value == "Default"

    def open(self) -> None:
        self.env = dict(os.environ)

    def size(self) -> tuple[int, int]:
        user = library("user32")
        user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        before = user.SetThreadDpiAwarenessContext(-4)
        scale = user.GetDpiForSystem() / 96
        size = round(user.GetSystemMetrics(0) / scale), round(user.GetSystemMetrics(1) / scale)
        user.SetThreadDpiAwarenessContext(before)
        return size

    def folders(self, home: Path) -> Mapping[str, str]:
        return {"HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home / "config"), "LOCALAPPDATA": str(home / "data")}

    def open_secrets(self, home: Path) -> None:
        if self.kept_apart:
            return
        if not self.secrets:
            raise BookError("Windows keeps one store of secrets for each person, so a book with `keyring` also states `secrets`, "
                            "the name its app saves them under")
        held = self.held()
        if held:
            raise BookError(f"you already keep {held[0][0]!r} in the Windows store of secrets, and a play of this app would overwrite it. "
                            "Play it as another person, or remove that secret first")
        self.kept_apart = True

    def close_secrets(self) -> None:
        if not self.kept_apart:
            return
        self.kept_apart = False
        store = library("advapi32")
        store.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        for target, kind in self.held():
            store.CredDeleteW(target, kind, 0)

    def held(self) -> list[tuple[str, int]]:
        """The secrets kept under the app's name, each with its kind."""
        store = library("advapi32")
        store.CredFree.argtypes = [ctypes.c_void_p]
        count, found = wintypes.DWORD(), ctypes.POINTER(ctypes.POINTER(Credential))()
        if not store.CredEnumerateW(None, 0, ctypes.byref(count), ctypes.byref(found)):
            return []
        every = [(found[at].contents.TargetName or "", found[at].contents.UserName or "", found[at].contents.Type) for at in range(count.value)]
        store.CredFree(found)
        wanted = self.secrets.lower()
        return [(target, kind) for target, user, kind in every if wanted in target.lower() or wanted in user.lower()]

    pointerless = ("-draw_mouse", "0")

    def filmed(self) -> list[str]:
        return ["-f", "gdigrab", "-framerate", "10", "-i", "desktop"]
