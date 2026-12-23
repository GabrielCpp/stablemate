"""The title of the window a desktop app shows, asked of the system that draws it."""

from __future__ import annotations

import ctypes
from typing import Any

LONGEST = 1024
ANY_TYPE = 0


def on_linux(window: Any) -> str:
    """The name the app gave its window in UTF-8, else the older one X keeps."""
    x, shown = window.x.x11, window.x.window()
    if shown is None:
        raise LookupError("the app shows no window")
    x.XInternAtom.restype, x.XInternAtom.argtypes = ctypes.c_ulong, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XGetWindowProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p)]
    for name, encoding in ((b"_NET_WM_NAME", "utf-8"), (b"WM_NAME", "latin-1")):
        held, shape, count, left, value = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        x.XGetWindowProperty(window.x.display, shown[0], x.XInternAtom(window.x.display, name, 0), 0, LONGEST, 0, ANY_TYPE,
                             ctypes.byref(held), ctypes.byref(shape), ctypes.byref(count), ctypes.byref(left), ctypes.byref(value))
        if value:
            read = ctypes.string_at(value, count.value) if shape.value == 8 else b""
            x.XFree(value)
            if read:
                return read.decode(encoding, "replace")
    return ""


def on_mac(window: Any) -> str:
    return str(window.one(window.front()[0], "AXTitle") or "")


def on_windows(window: Any) -> str:
    held = ctypes.create_unicode_buffer(LONGEST)
    window.screen.user.GetWindowTextW(window.window(), held, LONGEST)
    return held.value


READERS = {"linux": on_linux, "darwin": on_mac, "win32": on_windows}
