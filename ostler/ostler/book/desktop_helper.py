"""The one process that reads and drives a desktop app's window. ostler starts it on the system Python, which holds the
AT-SPI binding, inside the session the `Desktop` owns, and talks to it in JSON lines on its standard input and output.
ostler never imports this file.

Each request is `{"op": ..., ...}` and each answer is `{"ok": true, ...}` or `{"ok": false, "error": "..."}`."""

from __future__ import annotations

import ctypes
import ctypes.util
import importlib
import json
import sys
from typing import Any

gi: Any = importlib.import_module("gi")
gi.require_version("Atspi", "2.0")
Atspi: Any = importlib.import_module("gi.repository.Atspi")
GLib: Any = importlib.import_module("gi.repository.GLib")

VIEWABLE = 2
REVERT_TO_PARENT = 2
CURRENT_TIME = 0
SHIFTED = set('~!@#$%^&*()_+{}|:"<>?ABCDEFGHIJKLMNOPQRSTUVWXYZ')
KEYSYMS = {" ": "space", "!": "exclam", '"': "quotedbl", "#": "numbersign", "$": "dollar", "%": "percent", "&": "ampersand",
           "'": "apostrophe", "(": "parenleft", ")": "parenright", "*": "asterisk", "+": "plus", ",": "comma", "-": "minus",
           ".": "period", "/": "slash", ":": "colon", ";": "semicolon", "<": "less", "=": "equal", ">": "greater", "?": "question",
           "@": "at", "[": "bracketleft", "\\": "backslash", "]": "bracketright", "^": "asciicircum", "_": "underscore",
           "`": "grave", "{": "braceleft", "|": "bar", "}": "braceright", "~": "asciitilde", "\n": "Return", "\t": "Tab"}
MODIFIERS = {"ctrl": "Control_L", "shift": "Shift_L", "alt": "Alt_L", "super": "Super_L"}
STATES = {"enabled": "ENABLED", "sensitive": "SENSITIVE", "focused": "FOCUSED", "checked": "CHECKED", "selected": "SELECTED",
          "expanded": "EXPANDED", "editable": "EDITABLE", "showing": "SHOWING", "read-only": "READ_ONLY", "indeterminate": "INDETERMINATE",
          "pressed": "PRESSED", "invalid": "INVALID_ENTRY", "busy": "BUSY"}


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

    def focus(self, window: int) -> None:
        self.x11.XSetInputFocus(self.display, window, REVERT_TO_PARENT, CURRENT_TIME)
        self.x11.XSync(self.display, 0)

    def keycode(self, name: str) -> int:
        code = self.x11.XKeysymToKeycode(self.display, self.x11.XStringToKeysym(name.encode()))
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
            name = KEYSYMS.get(char, char)
            self.press(["Shift_L", name] if char in SHIFTED else [name])

    def combo(self, combo: str) -> None:
        parts = combo.split("+")
        self.press([MODIFIERS.get(part.lower(), part) for part in parts])

    def click(self, x: int, y: int) -> None:
        self.xtst.XTestFakeMotionEvent(self.display, -1, x, y, CURRENT_TIME)
        self.xtst.XTestFakeButtonEvent(self.display, 1, 1, CURRENT_TIME)
        self.xtst.XTestFakeButtonEvent(self.display, 1, 0, CURRENT_TIME)
        self.x11.XSync(self.display, 0)


def application(pid: int) -> Any:
    desktop = Atspi.get_desktop(0)
    for at in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(at)
        try:
            if app is not None and app.get_process_id() == pid:
                return app
        except GLib.Error:
            continue
    return None


def text_of(node: Any) -> str:
    text = node.get_text_iface()
    if text is None:
        return ""
    return Atspi.Text.get_text(text, 0, Atspi.Text.get_character_count(text)) or ""


def described(node: Any, path: list[int], origin: tuple[int, int]) -> dict[str, Any]:
    states = node.get_state_set()
    component = node.get_component_iface()
    box = (0, 0, 0, 0)
    if component is not None:
        extents = component.get_extents(Atspi.CoordType.WINDOW)
        box = (extents.x + origin[0], extents.y + origin[1], extents.x + origin[0] + extents.width, extents.y + origin[1] + extents.height)
    action = node.get_action_iface()
    actions = [action.get_action_name(at) for at in range(action.get_n_actions())] if action is not None else []
    value = node.get_value_iface()
    return {"path": path, "id": node.get_accessible_id() or "", "name": node.get_name() or "", "role": node.get_role_name() or "",
            "description": node.get_description() or "", "box": box, "text": text_of(node),
            "value": value.get_current_value() if value is not None else None,
            "states": sorted(word for word, state in STATES.items() if states.contains(getattr(Atspi.StateType, state))),
            "actions": actions}


def walk(node: Any, path: list[int], origin: tuple[int, int], out: list[dict[str, Any]]) -> None:
    try:
        out.append(described(node, path, origin))
        children = [node.get_child_at_index(at) for at in range(node.get_child_count())]
    except GLib.Error:
        return
    for at, child in enumerate(children):
        if child is not None:
            walk(child, [*path, at], origin, out)


def at_path(app: Any, path: list[int]) -> Any:
    node = app
    for at in path:
        node = node.get_child_at_index(at)
        if node is None:
            raise LookupError(f"no node at {path}")
    return node


class Helper:
    def __init__(self) -> None:
        self.x = X()
        self.pid = 0

    def app(self) -> Any:
        found = application(self.pid)
        if found is None:
            raise LookupError(f"no application of process {self.pid} on the accessibility bus")
        return found

    def node(self, request: dict[str, Any]) -> Any:
        node = at_path(self.app(), request["path"])
        wanted = request.get("id") or ""
        if wanted and (node.get_accessible_id() or "") != wanted:
            raise LookupError(f"the node at {request['path']} is no longer {wanted!r}")
        return node

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        op = request["op"]
        if op == "attach":
            self.pid = int(request["pid"])
            return {}
        if op == "window":
            window = self.x.window()
            if window is None:
                return {"window": None}
            if request.get("focus"):
                self.x.focus(window[0])
            return {"window": list(window[1:]), "origin": list(self.x.origin(window[0]))}
        if op == "tree":
            app = application(self.pid)
            window = self.x.window()
            if app is None or window is None:
                return {"nodes": []}
            nodes: list[dict[str, Any]] = []
            for at in range(app.get_child_count()):
                child = app.get_child_at_index(at)
                if child is not None:
                    walk(child, [at], self.x.origin(window[0]), nodes)
            return {"nodes": nodes}
        if op == "act":
            node = self.node(request)
            action = node.get_action_iface()
            if action is None or action.get_n_actions() == 0:
                return {"acted": False}
            return {"acted": bool(action.do_action(0))}
        if op == "focus":
            return {"focused": bool(self.node(request).get_component_iface().grab_focus())}
        if op == "type":
            self.x.type(request["text"])
            return {}
        if op == "keys":
            self.x.combo(request["combo"])
            return {}
        if op == "click":
            self.x.click(int(request["x"]), int(request["y"]))
            return {}
        raise ValueError(f"no op {op!r}")


def main() -> None:
    helper = Helper()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            answer = {"ok": True, **helper.handle(json.loads(line))}
        except (LookupError, ValueError, GLib.Error) as failed:
            answer = {"ok": False, "error": str(failed)}
        sys.stdout.write(json.dumps(answer) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
