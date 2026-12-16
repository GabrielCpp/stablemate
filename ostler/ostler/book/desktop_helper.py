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
Gio: Any = importlib.import_module("gi.repository.Gio")
GLib: Any = importlib.import_module("gi.repository.GLib")

Address = tuple[str, str]
Placed = tuple[list[int], Address]
Call = tuple[Address, str, str, Any]

ACCESSIBLE = "org.a11y.atspi.Accessible"
ACTION = "org.a11y.atspi.Action"
COMPONENT = "org.a11y.atspi.Component"
TEXT = "org.a11y.atspi.Text"
VALUE = "org.a11y.atspi.Value"
PROPERTIES = "org.freedesktop.DBus.Properties"
BUS = "org.freedesktop.DBus"
REGISTRY = "org.a11y.atspi.Registry"
ROOT = "/org/a11y/atspi/accessible/root"
NOTHING = "/org/a11y/atspi/null"
BATCH = 500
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


class Reader:
    """Reads a whole window off the accessibility bus. It sends the requests for many nodes at once and then collects the
    answers, so a busy machine makes the app wait for its turn a few times in a read and not once for each request."""

    def __init__(self) -> None:
        session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        address = session.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None, None, Gio.DBusCallFlags.NONE, -1, None)
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        self.bus = Gio.DBusConnection.new_for_address_sync(address.unpack()[0], flags, None, None)

    def ask(self, calls: list[Call]) -> list[Any]:
        """The value each call answers, in the order of `calls`, or None where the app refuses the call."""
        answers: list[Any] = [None] * len(calls)
        waiting = len(calls)

        def answered(bus: Any, result: Any, at: int) -> None:
            nonlocal waiting
            waiting -= 1
            try:
                answers[at] = plain(bus.call_finish(result).get_child_value(0))
            except GLib.Error:
                answers[at] = None

        for at, ((name, path), interface, method, arguments) in enumerate(calls):
            self.bus.call(name, path, interface, method, arguments, None, Gio.DBusCallFlags.NONE, -1, None, answered, at)
        while waiting:
            GLib.MainContext.default().iteration(True)
        return answers

    def window(self, pid: int, origin: tuple[int, int]) -> list[dict[str, Any]]:
        """Every node the app of process `pid` shows, each before its children. A node that left the window while it was
        read is left out with what it held."""
        apps = self.ask([((REGISTRY, ROOT), ACCESSIBLE, "GetChildren", None)])[0] or []
        owners = self.ask([((BUS, "/org/freedesktop/DBus"), BUS, "GetConnectionUnixProcessID", GLib.Variant("(s)", (name,))) for name, _ in apps])
        found: list[dict[str, Any]] = []
        level: list[Placed] = [([], app) for app, owner in zip(apps, owners, strict=True) if owner == pid][:1]
        while level:
            below: list[Placed] = []
            for start in range(0, len(level), BATCH):
                batch = level[start:start + BATCH]
                children = self.ask([(address, ACCESSIBLE, "GetChildren", None) for _, address in batch])
                below += [([*path, at], child) for (path, _), held in zip(batch, children, strict=True)
                          for at, child in enumerate(held or []) if child[1] != NOTHING]
            level = []
            for start in range(0, len(below), BATCH):
                batch = below[start:start + BATCH]
                for placed, node in zip(batch, self.described(batch, origin), strict=True):
                    if node is not None:
                        found.append(node)
                        level.append(placed)
        return sorted(found, key=lambda node: node["path"])

    def described(self, placed: list[Placed], origin: tuple[int, int]) -> list[dict[str, Any] | None]:
        """Each node as the driver reads it, or None for one that left the window and answered only some of the calls."""
        nodes = [address for _, address in placed]
        every = GLib.Variant("(s)", (ACCESSIBLE,))
        own = self.ask([(node, PROPERTIES, "GetAll", every) for node in nodes]
                       + [(node, ACCESSIBLE, method, None) for method in ("GetRole", "GetState", "GetInterfaces") for node in nodes])
        properties, roles, states, offers = (own[at:at + len(nodes)] for at in range(0, len(own), len(nodes)))
        window = GLib.Variant("(u)", (int(Atspi.CoordType.WINDOW),))
        boxes = self.offered(nodes, offers, COMPONENT, "GetExtents", [window] * len(nodes), (-origin[0], -origin[1], 0, 0))
        lengths = self.offered(nodes, offers, TEXT, "CharacterCount", None, 0)
        spans = {length: GLib.Variant("(ii)", (0, length)) for length in {0, *lengths} - {None}}
        texts = self.offered(nodes, offers, TEXT, "GetText", [spans[length or 0] for length in lengths], "")
        values = self.offered(nodes, offers, VALUE, "CurrentValue", None, None)
        counts = self.offered(nodes, offers, ACTION, "NActions", None, 0)
        places = [GLib.Variant("(i)", (at,)) for at in range(max((count or 0 for count in counts), default=0))]
        names = iter(self.ask([(node, ACTION, "GetName", place) for node, count in zip(nodes, counts, strict=True)
                               for place in places[:count or 0]]))
        read: list[dict[str, Any] | None] = []
        for at, (path, _) in enumerate(placed):
            actions = [next(names) for _ in range(counts[at] or 0)]
            if None in (properties[at], roles[at], states[at], offers[at], boxes[at], lengths[at], texts[at], counts[at], *actions):
                read.append(None)
                continue
            x, y, width, height = boxes[at]
            read.append({"path": path, "id": properties[at].get("AccessibleId") or "", "name": properties[at].get("Name") or "",
                         "role": Atspi.role_get_name(Atspi.Role(roles[at])) or "", "description": properties[at].get("Description") or "",
                         "box": (x + origin[0], y + origin[1], x + origin[0] + width, y + origin[1] + height), "text": texts[at],
                         "value": values[at], "states": sorted(word for word, state in STATES.items() if holds(states[at], state)),
                         "actions": actions})
        return read

    def offered(self, nodes: list[Address], offers: list[Any], interface: str, member: str, arguments: list[Any] | None, absent: Any) -> list[Any]:
        """What each node answers to the method `member` with its arguments, or for the property `member` when `arguments`
        is None. A node that does not offer `interface` is not asked and gives `absent`."""
        asked = [at for at, held in enumerate(offers) if interface in (held or [])]
        answers: list[Any] = [absent] * len(nodes)
        named = GLib.Variant("(ss)", (interface, member))
        calls = [(nodes[at], PROPERTIES, "Get", named) if arguments is None
                 else (nodes[at], interface, member, arguments[at]) for at in asked]
        for at, answer in zip(asked, self.ask(calls), strict=True):
            answers[at] = answer
        return answers


def plain(answer: Any) -> Any:
    """`answer` as Python values. The shapes a read meets for each node skip `unpack`, which walks an answer in Python."""
    shape = answer.get_type_string()
    if shape == "v":
        return plain(answer.get_variant())
    if shape == "as":
        return answer.get_strv()
    if shape == "a{sv}":
        return {key: value.get_string() for key in ("AccessibleId", "Name", "Description") if (value := answer.lookup_value(key, None)) is not None}
    return answer.unpack()


def holds(words: list[int], state: str) -> bool:
    bit = int(getattr(Atspi.StateType, state))
    return bool(words[bit // 32] >> (bit % 32) & 1)


def at_path(app: Any, path: list[int]) -> Any:
    node = app
    for at in path:
        node = node.get_child_at_index(at)
        if node is None:
            raise LookupError(f"no node at {path}")
    return node


class Ear:
    """Hears what the app tells a screen reader, as its text and its urgency, from the moment it is made."""

    def __init__(self) -> None:
        self.heard: list[list[Any]] = []
        self.listener = Atspi.EventListener.new(self.hear)
        self.listener.register("object:announcement")

    def hear(self, event: Any) -> None:
        self.heard.append([str(event.any_data), int(event.detail1)])

    def taken(self) -> list[list[Any]]:
        """What was heard since the last time this was asked, every event that reached this process included."""
        while GLib.MainContext.default().iteration(False):
            continue
        heard, self.heard = self.heard, []
        return heard


class Helper:
    def __init__(self) -> None:
        self.x = X()
        self.reader = Reader()
        self.ear = Ear()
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
        if op == "resize":
            window = self.x.window()
            if window is None:
                raise LookupError("the app shows no window to resize")
            self.x.resize(window[0], int(request["width"]), int(request["height"]))
            return {}
        if op == "heard":
            return {"heard": self.ear.taken()}
        if op == "tree":
            window = self.x.window()
            return {"nodes": self.reader.window(self.pid, self.x.origin(window[0])) if window is not None else []}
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
