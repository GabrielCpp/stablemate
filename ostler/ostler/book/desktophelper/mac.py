"""The window of a Mac app, read over the macOS accessibility service and driven with the input of the person signed in."""

from __future__ import annotations

import importlib
from typing import Any

ATTRIBUTES = ("AXRole", "AXSubrole", "AXIdentifier", "AXTitle", "AXDescription", "AXValue", "AXHelp", "AXPosition", "AXSize", "AXEnabled",
              "AXFocused", "AXSelected", "AXExpanded", "AXInvalid", "AXElementBusy", "AXChildren")
SUBROLES = {"AXSecureTextField": "password text", "AXSearchField": "entry", "AXTabButton": "page tab", "AXApplicationAlert": "alert",
            "AXApplicationStatus": "status bar", "AXLandmarkForm": "form", "AXOutlineRow": "tree item", "AXTableRow": "table row",
            "AXToggle": "toggle button", "AXSwitch": "toggle button", "AXApplicationAlertDialog": "alert dialog"}
ROLES = {"AXButton": "push button", "AXCheckBox": "check box", "AXComboBox": "combo box", "AXPopUpButton": "combo box", "AXTextField": "entry",
         "AXTextArea": "entry", "AXLink": "link", "AXImage": "image", "AXList": "list", "AXMenuItem": "menu item", "AXHeading": "heading",
         "Heading": "heading", "AXProgressIndicator": "progress bar", "AXRadioButton": "radio button", "AXStaticText": "label",
         "AXOutline": "tree", "AXTable": "table", "AXRow": "table row", "AXWindow": "frame"}
WINDOW_BUTTONS = {"AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton"}
TOLD = {"expanded": "AXExpanded", "invalid": "AXInvalid", "busy": "AXElementBusy"}
LETTERS = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
           "y": 16, "t": 17, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46}
LINES = 3
KEYS = {**LETTERS, "return": 36, "tab": 48, "space": 49, "backspace": 51, "escape": 53, "left": 123, "right": 124, "down": 125, "up": 126, "delete": 117,
        "home": 115, "end": 119, "page_up": 116, "page_down": 121, "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
        "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111}
MODIFIERS = {"ctrl": (55, 1 << 20), "super": (55, 1 << 20), "shift": (56, 1 << 17), "alt": (58, 1 << 19)}
ANNOUNCED = "AXAnnouncementRequested"
URGENT = 90
POINT, SIZE, FAILED = 1, 2, 5
HANDLED_SOURCE = 4
TITLE_BAR = 28


def role_of(read: dict[str, Any], parent: str) -> str:
    """The AT-SPI word for what the node is. A list tells its entries apart only by where they sit."""
    role, subrole = str(read.get("AXRole") or ""), str(read.get("AXSubrole") or "")
    if parent == "list" and role in ("AXStaticText", "AXGroup"):
        return "list item"
    return SUBROLES.get(subrole) or ROLES.get(role, "panel")


def states_of(read: dict[str, Any], role: str) -> tuple[set[str], set[str]]:
    """The states the node holds, and those its app tells macOS nothing of."""
    ticked = role in ("check box", "toggle button", "radio button", "page tab", "menu item")
    value = read.get("AXValue")
    on, mixed = ticked and value in (1, "1", True), ticked and value in (2, "2")
    states = {word for word, held in (("enabled", read.get("AXEnabled") is not False), ("focused", read.get("AXFocused")), ("showing", True),
                                      ("selected", read.get("AXSelected") or (role == "page tab" and on)), ("expanded", read.get("AXExpanded")),
                                      ("checked", on), ("pressed", on), ("indeterminate", mixed), ("busy", read.get("AXElementBusy")),
                                      ("invalid", read.get("AXInvalid") not in (None, False, "false")),
                                      ("editable", role in ("entry", "password text"))) if held}
    return states, {word for word, attribute in TOLD.items() if read.get(attribute) is None}


class Window:
    def __init__(self) -> None:
        self.ax: Any = importlib.import_module("ApplicationServices")
        self.quartz: Any = importlib.import_module("Quartz")
        self.loop: Any = importlib.import_module("CoreFoundation")
        self.objc: Any = importlib.import_module("objc")
        self.refusals: tuple[type[BaseException], ...] = (self.objc.error,)
        self.said: list[list[Any]] = []
        self.held = 0

        @self.objc.callbackFor(self.ax.AXObserverCreateWithInfoCallback)
        def hears(observer: Any, element: Any, notification: str, info: Any, kept: Any) -> None:
            told = info or {}
            self.said.append([str(told.get("AXAnnouncementKey") or ""), 2 if int(told.get("AXPriorityKey") or 0) >= URGENT else 1])

        self.hears = hears
        self.attach(0)

    def attach(self, pid: int) -> None:
        self.pid = pid
        self.app: Any = self.ax.AXUIElementCreateApplication(pid) if pid else None
        self.observer: Any = None
        self.elements: dict[tuple[int, ...], Any] = {}

    def listen(self) -> None:
        """Hears the app from here on. An app that is still starting refuses, and the next read of its window asks again."""
        if self.observer is not None:
            return
        failed, observer = self.ax.AXObserverCreateWithInfoCallback(self.pid, self.hears, None)
        if failed or self.ax.AXObserverAddNotification(observer, self.app, ANNOUNCED, None):
            return
        self.loop.CFRunLoopAddSource(self.loop.CFRunLoopGetCurrent(), self.ax.AXObserverGetRunLoopSource(observer), self.loop.kCFRunLoopDefaultMode)
        self.observer = observer

    def heard(self) -> list[list[Any]]:
        while self.loop.CFRunLoopRunInMode(self.loop.kCFRunLoopDefaultMode, 0.01, True) == HANDLED_SOURCE:
            continue
        said, self.said = self.said, []
        return said

    def one(self, element: Any, attribute: str) -> Any:
        failed, value = self.ax.AXUIElementCopyAttributeValue(element, attribute, None)
        return None if failed else value

    def read(self, element: Any) -> dict[str, Any]:
        failed, values = self.ax.AXUIElementCopyMultipleAttributeValues(element, ATTRIBUTES, 0, None)
        return {} if failed else {name: self.plain(value) for name, value in zip(ATTRIBUTES, values, strict=True)}

    def plain(self, value: Any) -> Any:
        if not isinstance(value, self.ax.AXValueRef):
            return value
        kind = self.ax.AXValueGetType(value)
        if kind not in (POINT, SIZE):
            return None
        _, pair = self.ax.AXValueGetValue(value, kind, None)
        return tuple(pair)

    def window(self) -> tuple[Any, dict[str, Any]] | None:
        """The largest window the app shows, with what it says of itself."""
        shown = [(element, self.read(element)) for element in self.one(self.app, "AXWindows") or ()]
        sized = [(read["AXSize"][0] * read["AXSize"][1], at) for at, (_, read) in enumerate(shown) if read.get("AXSize") and read.get("AXPosition")]
        return shown[max(sized)[1]] if sized else None

    def front(self) -> tuple[Any, dict[str, Any]]:
        window = self.window()
        if window is None:
            raise LookupError("the app shows no window")
        return window

    def bar(self, read: dict[str, Any]) -> int:
        """The height of the title bar: what the window is taller by than what the app draws in."""
        width, height = read["AXSize"]
        drawn = [held["AXSize"][1] for child in read.get("AXChildren") or () if (held := self.read(child)).get("AXSize")
                 and held.get("AXSubrole") not in WINDOW_BUTTONS and held["AXSize"][0] == width]
        return round(height - max(drawn)) if drawn else TITLE_BAR

    def shown(self, focus: bool) -> list[int] | None:
        window = self.window()
        if window is None:
            return None
        self.listen()
        if focus and not self.one(self.app, "AXFrontmost"):
            self.ax.AXUIElementSetAttributeValue(self.app, "AXFrontmost", True)
            self.ax.AXUIElementPerformAction(window[0], "AXRaise")
        (x, y), (width, height), bar = window[1]["AXPosition"], window[1]["AXSize"], self.bar(window[1])
        return [round(x), round(y) + bar, round(width), round(height) - bar]

    def resize(self, width: int, height: int) -> None:
        element, read = self.front()
        for attribute, kind, pair in (("AXPosition", POINT, self.quartz.CGPointMake(0, 0)),
                                      ("AXSize", SIZE, self.quartz.CGSizeMake(width, height + self.bar(read)))):
            self.ax.AXUIElementSetAttributeValue(element, attribute, self.ax.AXValueCreate(kind, pair))

    def tree(self) -> list[dict[str, Any]]:
        window = self.window()
        self.elements = {}
        if window is None:
            return []
        nodes: list[dict[str, Any]] = []
        waiting: list[tuple[tuple[int, ...], Any, str]] = [((0,), window[0], "")]
        while waiting:
            path, element, parent = waiting.pop()
            read = self.read(element)
            if not read or read.get("AXSubrole") in WINDOW_BUTTONS:
                continue
            role = role_of(read, parent)
            failed, actions = self.ax.AXUIElementCopyActionNames(element, None)
            self.elements[path] = element
            nodes.append(described(path, read, role, [] if failed else [action for action in actions if action in ("AXPress", "AXPick")]))
            children = read.get("AXChildren") or ()
            waiting += [((*path, at), children[at], role) for at in reversed(range(len(children)))]
        return nodes

    def node(self, path: list[int], wanted: str) -> Any:
        element = self.elements.get(tuple(path))
        if element is None or (wanted and self.one(element, "AXIdentifier") != wanted):
            raise LookupError(f"the node at {path} is no longer {wanted!r}")
        return element

    def act(self, path: list[int], wanted: str) -> bool:
        element = self.node(path, wanted)
        return any(self.ax.AXUIElementPerformAction(element, action) == 0 for action in ("AXPress", "AXPick"))

    def focus(self, path: list[int], wanted: str) -> bool:
        return self.ax.AXUIElementSetAttributeValue(self.node(path, wanted), "AXFocused", True) == 0

    def in_front(self) -> None:
        """Refuses input while another app has the keyboard, so nothing is typed into what the person keeps open."""
        if not self.one(self.app, "AXFrontmost"):
            raise LookupError("another app took the keyboard from the app")

    def stroke(self, code: int, down: bool, flags: int = 0, text: str = "") -> None:
        event = self.quartz.CGEventCreateKeyboardEvent(None, code, down)
        self.quartz.CGEventSetFlags(event, flags)
        if text:
            self.quartz.CGEventKeyboardSetUnicodeString(event, len(text.encode("utf-16-le")) // 2, text)
        self.quartz.CGEventPost(self.quartz.kCGHIDEventTap, event)

    def press(self, code: int, flags: int = 0, text: str = "") -> None:
        for down in (True, False):
            self.stroke(code, down, flags, text)

    def type(self, text: str) -> None:
        self.in_front()
        for char in text:
            if char in "\n\t":
                self.press(KEYS["return" if char == "\n" else "tab"])
            else:
                self.press(0, text=char)

    def keys(self, combo: str) -> None:
        self.in_front()
        *held, key = combo.lower().split("+")
        if key not in KEYS or not set(held) <= set(MODIFIERS):
            raise ValueError(f"the keyboard has no key for {combo!r}")
        self.hold(held, True)
        self.press(KEYS[key], self.held)
        self.hold(held[::-1], False)

    def hold(self, names: list[str], down: bool) -> None:
        """Keeps what is held for the pointer too, because a mouse event says by itself which keys were down."""
        if down:
            self.in_front()
        for name in names:
            code, flag = MODIFIERS[name]
            self.held = self.held | flag if down else self.held & ~flag
            self.stroke(code, down, self.held)

    def point(self, x: int, y: int, hold: bool | None) -> None:
        if hold:
            self.in_front()
            kinds = (self.quartz.kCGEventMouseMoved, self.quartz.kCGEventLeftMouseDown)
        else:
            kinds = (self.quartz.kCGEventLeftMouseDragged if hold is None else self.quartz.kCGEventLeftMouseUp,)
        for kind in kinds:
            event = self.quartz.CGEventCreateMouseEvent(None, kind, (x, y), 0)
            self.quartz.CGEventSetFlags(event, self.held)
            self.quartz.CGEventPost(self.quartz.kCGHIDEventTap, event)

    def wheel(self, x: int, y: int, notches: int) -> None:
        self.in_front()
        for event in (self.quartz.CGEventCreateMouseEvent(None, self.quartz.kCGEventMouseMoved, (x, y), 0),
                      self.quartz.CGEventCreateScrollWheelEvent(None, self.quartz.kCGScrollEventUnitLine, 1, -notches * LINES)):
            self.quartz.CGEventPost(self.quartz.kCGHIDEventTap, event)


def described(path: tuple[int, ...], read: dict[str, Any], role: str, actions: list[str]) -> dict[str, Any]:
    states, unread = states_of(read, role)
    (x, y), (width, height) = read.get("AXPosition") or (0, 0), read.get("AXSize") or (0, 0)
    value = read.get("AXValue")
    text = value if isinstance(value, str) and role != "password text" else ""
    return {"path": list(path), "id": str(read.get("AXIdentifier") or ""), "name": str(read.get("AXTitle") or read.get("AXDescription") or ""),
            "role": role, "description": str(read.get("AXHelp") or ""), "text": str(text),
            "box": [round(x), round(y), round(x + width), round(y + height)], "states": sorted(states), "unread": sorted(unread), "actions": actions}

