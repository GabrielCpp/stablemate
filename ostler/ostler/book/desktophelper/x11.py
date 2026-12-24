"""The X display a Linux app draws on, and the keys, clicks and wheel turns sent to it."""

from __future__ import annotations

import ctypes
import ctypes.util

VIEWABLE = 2
REVERT_TO_PARENT = 2
CURRENT_TIME = 0
WHEEL_UP, WHEEL_DOWN = 4, 5
SHIFTED = set('~!@#$%^&*()_+{}|:"<>?ABCDEFGHIJKLMNOPQRSTUVWXYZ')
KEYSYMS = {" ": "space", "!": "exclam", '"': "quotedbl", "#": "numbersign", "$": "dollar", "%": "percent", "&": "ampersand",
           "'": "apostrophe", "(": "parenleft", ")": "parenright", "*": "asterisk", "+": "plus", ",": "comma", "-": "minus",
           ".": "period", "/": "slash", ":": "colon", ";": "semicolon", "<": "less", "=": "equal", ">": "greater", "?": "question",
           "@": "at", "[": "bracketleft", "\\": "backslash", "]": "bracketright", "^": "asciicircum", "_": "underscore",
           "`": "grave", "{": "braceleft", "|": "bar", "}": "braceright", "~": "asciitilde", "\n": "Return", "\t": "Tab"}
MODIFIERS = {"ctrl": "Control_L", "shift": "Shift_L", "alt": "Alt_L", "super": "Super_L"}


class Attributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int), ("visual", ctypes.c_void_p), ("root", ctypes.c_ulong),
                ("klass", ctypes.c_int), ("bit_gravity", ctypes.c_int), ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong), ("save_under", ctypes.c_int),
                ("colormap", ctypes.c_ulong), ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int),
                ("all_event_masks", ctypes.c_long), ("your_event_mask", ctypes.c_long), ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]


def library(name: str) -> ctypes.CDLL:
    path = ctypes.util.find_library(name)
    if path is None:
        raise SystemExit(f"the desktop helper needs the library {name}, which is not installed")
    return ctypes.CDLL(path)


class X:
    """The X display the app draws on: its top window, the focus, and keys and clicks sent through XTest."""

    def __init__(self) -> None:
        self.x11 = library("X11")
        self.xtst = library("Xtst")
        x11 = self.x11
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x11.XStringToKeysym.restype = ctypes.c_ulong
        x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
        x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                   ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
        x11.XFree.argtypes = [ctypes.c_void_p]
        x11.XGetWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Attributes)]
        x11.XResizeWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_uint, ctypes.c_uint]
        x11.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        x11.XTranslateCoordinates.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                              ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong)]
        self.xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.xtst.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        self.display = x11.XOpenDisplay(None)
        if not self.display:
            raise SystemExit("the desktop helper could not open the X display")
        self.root = x11.XDefaultRootWindow(self.display)
        self.refused = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(self.outlive)
        x11.XSetErrorHandler(self.refused)

    def outlive(self, display: int, error: int) -> int:
        """Keeps the helper alive when a window it asked about is already gone. Without it, X ends the process."""
        return 0

    def window(self) -> tuple[int, int, int, int, int] | None:
        """The app's top window as (id, x, y, width, height), the largest viewable child of the root, or None."""
        root, parent = ctypes.c_ulong(), ctypes.c_ulong()
        children = ctypes.POINTER(ctypes.c_ulong)()
        count = ctypes.c_uint()
        if not self.x11.XQueryTree(self.display, self.root, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(children), ctypes.byref(count)):
            return None
        best = None
        for at in range(count.value):
            attributes = Attributes()
            window = children[at]
            if not self.x11.XGetWindowAttributes(self.display, window, ctypes.byref(attributes)):
                continue
            if attributes.map_state != VIEWABLE or attributes.width < 50 or attributes.height < 50:
                continue
            if best is None or attributes.width * attributes.height > best[3] * best[4]:
                best = (window, attributes.x, attributes.y, attributes.width, attributes.height)
        if children:
            self.x11.XFree(children)
        return best

    def origin(self, window: int) -> tuple[int, int]:
        x, y, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
        self.x11.XTranslateCoordinates(self.display, window, self.root, 0, 0, ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
        return x.value, y.value

    def resize(self, window: int, width: int, height: int) -> None:
        self.x11.XResizeWindow(self.display, window, width, height)
        self.x11.XSync(self.display, 0)

    def focus(self, window: int) -> None:
        self.x11.XSetInputFocus(self.display, window, REVERT_TO_PARENT, CURRENT_TIME)
        self.x11.XSync(self.display, 0)

    def keycode(self, name: str) -> int:
        symbol = self.x11.XStringToKeysym(name.encode())
        code = self.x11.XKeysymToKeycode(self.display, symbol) if symbol else 0
        if not code:
            raise ValueError(f"the display has no key for {name!r}")
        return code

    def press(self, names: list[str]) -> None:
        codes = [self.keycode(name) for name in names]
        for code in codes:
            self.xtst.XTestFakeKeyEvent(self.display, code, 1, CURRENT_TIME)
        for code in reversed(codes):
            self.xtst.XTestFakeKeyEvent(self.display, code, 0, CURRENT_TIME)
        self.x11.XSync(self.display, 0)

    def type(self, text: str) -> None:
        for char in text:
            self.press(["Shift_L", KEYSYMS.get(char, char)] if char in SHIFTED else [KEYSYMS.get(char, char)])

    def combo(self, combo: str) -> None:
        *held, key = combo.split("+")
        shift = ["shift"] if key in SHIFTED and key in KEYSYMS else []
        self.press([*dict.fromkeys(MODIFIERS.get(each.lower(), each) for each in held + shift), KEYSYMS.get(key, key)])

    def hold(self, names: list[str], down: bool) -> None:
        for name in names:
            self.xtst.XTestFakeKeyEvent(self.display, self.keycode(MODIFIERS[name]), int(down), CURRENT_TIME)
        self.x11.XSync(self.display, 0)

    def point(self, x: int, y: int, hold: bool | None) -> None:
        self.xtst.XTestFakeMotionEvent(self.display, -1, x, y, CURRENT_TIME)
        if hold is not None:
            self.xtst.XTestFakeButtonEvent(self.display, 1, int(hold), CURRENT_TIME)
        self.x11.XSync(self.display, 0)

    def wheel(self, x: int, y: int, notches: int) -> None:
        self.point(x, y, None)
        for down in (1, 0) * abs(notches):
            self.xtst.XTestFakeButtonEvent(self.display, WHEEL_DOWN if notches > 0 else WHEEL_UP, down, CURRENT_TIME)
        self.x11.XSync(self.display, 0)
