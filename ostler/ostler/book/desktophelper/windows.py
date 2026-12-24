"""The window of a Windows app, read over UI Automation and driven with the input of the person signed in. Sizes and boxes
are those the app lays itself out in, so a display scale does not change what a book says."""

from __future__ import annotations

import ctypes
import importlib
import sys
from ctypes import wintypes
from typing import Any

BOX, CONTROL, NAME, HAS_FOCUS, IS_ENABLED, AUTOMATION_ID, HELP, IS_PASSWORD, IS_OFFSCREEN = (
    30001, 30003, 30005, 30008, 30010, 30011, 30013, 30019, 30022)
CAN_EXPAND, CAN_INVOKE, CAN_SELECT, CAN_TOGGLE, HAS_VALUE = 30028, 30031, 30036, 30041, 30043
VALUE, VALUE_READ_ONLY, EXPANDED, SELECTED, TOGGLED = 30045, 30046, 30070, 30079, 30086
ARIA_ROLE, ARIA_PROPERTIES, IS_VALID, LIVE, DESCRIPTION = 30101, 30102, 30103, 30135, 30159
READ = (BOX, CONTROL, NAME, HAS_FOCUS, IS_ENABLED, AUTOMATION_ID, HELP, IS_PASSWORD, IS_OFFSCREEN, CAN_EXPAND, CAN_INVOKE, CAN_SELECT,
        CAN_TOGGLE, HAS_VALUE, VALUE, VALUE_READ_ONLY, EXPANDED, SELECTED, TOGGLED, ARIA_ROLE, ARIA_PROPERTIES, IS_VALID, LIVE, DESCRIPTION)
SUBTREE = 7
LIVE_REGION_CHANGED = 20024
URGENT_NOTICES = {0, 1}
TITLE_BAR = 50037
PATTERNS = {CAN_INVOKE: (10000, "IUIAutomationInvokePattern", "Invoke"), CAN_TOGGLE: (10015, "IUIAutomationTogglePattern", "Toggle"),
            CAN_SELECT: (10010, "IUIAutomationSelectionItemPattern", "Select"),
            CAN_EXPAND: (10005, "IUIAutomationExpandCollapsePattern", "Expand")}
ARIA = {"alert": "alert", "button": "push button", "checkbox": "check box", "combobox": "combo box", "form": "form", "heading": "heading",
        "img": "image", "link": "link", "list": "list", "listbox": "list box", "listitem": "list item", "menuitem": "menu item",
        "option": "list item", "progressbar": "progress bar", "row": "table row", "searchbox": "entry", "tab": "page tab",
        "table": "table", "tree": "tree", "treeitem": "tree item", "alertdialog": "alert dialog"}
CONTROLS = {50000: "push button", 50002: "check box", 50003: "combo box", 50004: "entry", 50005: "link", 50006: "image", 50007: "list item",
            50008: "list", 50011: "menu item", 50012: "progress bar", 50013: "radio button", 50019: "page tab", 50020: "label", 50023: "tree",
            50024: "tree item", 50026: "panel", 50029: "table row", 50032: "frame", 50036: "table"}
KEYS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "super": 0x5B, "backspace": 0x08, "tab": 0x09, "return": 0x0D, "escape": 0x1B,
        "space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "delete": 0x2E, "home": 0x24, "end": 0x23,
        "page_up": 0x21, "page_down": 0x22, **{f"f{at}": 0x6F + at for at in range(1, 13)}}
KEY_UP, UNICODE = 0x0002, 0x0004
LEFT_DOWN, LEFT_UP = 0x0002, 0x0004
WHEEL, NOTCH = 0x0800, 120
NO_ORDER_NO_FOCUS = 0x0004 | 0x0010
CLOAKED = 14
PLACE_OF_CODE, EXTENDED = 4, 0x0001
PER_MONITOR_V2 = -4


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class AnyInput(ctypes.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("of", AnyInput)]


class ProcessEntry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class Screen:
    """The desktop of the person signed in: the app's window on it, and the keys and clicks sent to it."""

    def __init__(self) -> None:
        dll: Any = getattr(ctypes, "WinDLL")
        self.user: Any = dll("user32", use_last_error=True)
        self.kernel: Any = dll("kernel32", use_last_error=True)
        self.dwm: Any = dll("dwmapi")
        user = self.user
        user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user.SetProcessDpiAwarenessContext(PER_MONITOR_V2)
        user.GetForegroundWindow.restype = wintypes.HWND
        for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetDpiForWindow"):
            getattr(user, name).argtypes = [wintypes.HWND]
        user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        for name in ("GetClientRect", "GetWindowRect"):
            getattr(user, name).argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(Input), ctypes.c_int]
        self.dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        self.kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        for name in ("Process32FirstW", "Process32NextW"):
            getattr(self.kernel, name).argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.visited: Any = getattr(ctypes, "WINFUNCTYPE")(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user.EnumWindows.argtypes = [self.visited, wintypes.LPARAM]

    def family(self, pid: int) -> set[int]:
        """`pid` and every process it started, because a launcher shows the window from a process of its own."""
        taken = self.kernel.CreateToolhelp32Snapshot(0x2, 0)
        entry = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry))
        parents: dict[int, int] = {}
        more = self.kernel.Process32FirstW(taken, ctypes.byref(entry))
        while more:
            parents[entry.th32ProcessID] = entry.th32ParentProcessID
            more = self.kernel.Process32NextW(taken, ctypes.byref(entry))
        self.kernel.CloseHandle(taken)
        family = {pid}
        while grown := {child for child, parent in parents.items() if parent in family} - family:
            family |= grown
        return family

    def window(self, pid: int) -> int | None:
        """The largest window the app shows."""
        family = self.family(pid)
        shown: list[tuple[int, int]] = []

        def visit(window: int, _: int) -> bool:
            owner, cloaked = wintypes.DWORD(), wintypes.DWORD()
            self.user.GetWindowThreadProcessId(window, ctypes.byref(owner))
            if owner.value in family and self.user.IsWindowVisible(window):
                self.dwm.DwmGetWindowAttribute(window, CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                _, _, width, height = self.inside(window)
                if not cloaked.value and width >= 50 and height >= 50:
                    shown.append((width * height, window))
            return True

        self.user.EnumWindows(self.visited(visit), 0)
        return max(shown)[1] if shown else None

    def inside(self, window: int) -> tuple[int, int, int, int]:
        """The place and the size of what the app draws in, its border and title bar left out."""
        rect, corner = wintypes.RECT(), wintypes.POINT()
        self.user.GetClientRect(window, ctypes.byref(rect))
        self.user.ClientToScreen(window, ctypes.byref(corner))
        return corner.x, corner.y, rect.right, rect.bottom

    def scale(self, window: int) -> float:
        return (self.user.GetDpiForWindow(window) or 96) / 96

    def resize(self, window: int, width: int, height: int) -> None:
        outer, scale = wintypes.RECT(), self.scale(window)
        self.user.GetWindowRect(window, ctypes.byref(outer))
        _, _, across, down = self.inside(window)
        self.user.SetWindowPos(window, None, 0, 0, round(width * scale) + (outer.right - outer.left) - across,
                               round(height * scale) + (outer.bottom - outer.top) - down, NO_ORDER_NO_FOCUS)

    def focus(self, window: int) -> None:
        if self.user.GetForegroundWindow() == window:
            return
        if self.user.IsIconic(window):
            self.user.ShowWindow(window, 9)
        self.send([Input(type=0)])
        self.user.SetForegroundWindow(window)

    def send(self, inputs: list[Input]) -> None:
        if self.user.SendInput(len(inputs), (Input * len(inputs))(*inputs), ctypes.sizeof(Input)) != len(inputs):
            raise ValueError("Windows took no input: the screen is locked, or an app with more rights has it")

    def key(self, code: int, flags: int, scan: int = 0) -> Input:
        return Input(type=1, of=AnyInput(ki=KeyInput(wVk=code, wScan=scan, dwFlags=flags)))

    def type(self, text: str) -> None:
        for char in text:
            if char in "\n\t":
                self.combo("Return" if char == "\n" else "Tab")
                continue
            wide = char.encode("utf-16-le")
            units = [int.from_bytes(wide[at:at + 2], "little") for at in range(0, len(wide), 2)]
            self.send([self.key(0, UNICODE | up, unit) for up in (0, KEY_UP) for unit in units])

    def combo(self, combo: str) -> None:
        codes = [code_of(part) for part in combo.split("+")]
        self.send([self.pressed(code, 0) for code in codes] + [self.pressed(code, KEY_UP) for code in reversed(codes)])

    def pressed(self, code: int, flags: int) -> Input:
        """A key with its place on the keyboard, because many apps read the place and not the code."""
        place = self.user.MapVirtualKeyW(code, PLACE_OF_CODE)
        return self.key(code, flags | (EXTENDED if place >> 8 else 0), place & 0xFF)

    def hold(self, names: list[str], down: bool) -> None:
        if names:
            self.send([self.pressed(code_of(name), 0 if down else KEY_UP) for name in names])

    def point(self, x: int, y: int, hold: bool | None) -> None:
        self.user.SetCursorPos(x, y)
        if hold is not None:
            self.send([Input(type=0, of=AnyInput(mi=MouseInput(dwFlags=LEFT_DOWN if hold else LEFT_UP)))])

    def wheel(self, notches: int) -> None:
        self.send([Input(type=0, of=AnyInput(mi=MouseInput(mouseData=-notches * NOTCH & 0xFFFFFFFF, dwFlags=WHEEL)))])


def code_of(key: str) -> int:
    if key.lower() in KEYS:
        return KEYS[key.lower()]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    raise ValueError(f"the keyboard has no key for {key!r}")


def role_of(read: dict[int, Any]) -> str:
    """The AT-SPI word for what the node is. Its ARIA role says more than its control type, when the app gives one."""
    if read[IS_PASSWORD]:
        return "password text"
    role = ARIA.get(str(read[ARIA_ROLE] or "").lower()) or CONTROLS.get(read[CONTROL] or 0, "panel")
    return "toggle button" if role == "push button" and read[CAN_TOGGLE] else role


def states_of(read: dict[int, Any]) -> tuple[set[str], set[str]]:
    """The states the node holds, and those its app tells Windows nothing of."""
    states = {word for word, held in (("enabled", read[IS_ENABLED]), ("focused", read[HAS_FOCUS]), ("showing", not read[IS_OFFSCREEN]),
                                      ("selected", read[CAN_SELECT] and read[SELECTED]), ("expanded", read[CAN_EXPAND] and read[EXPANDED] in (1, 2)),
                                      ("checked", read[CAN_TOGGLE] and read[TOGGLED] == 1), ("pressed", read[CAN_TOGGLE] and read[TOGGLED] == 1),
                                      ("indeterminate", read[CAN_TOGGLE] and read[TOGGLED] == 2), ("invalid", read[IS_VALID] is False),
                                      ("read-only", read[HAS_VALUE] and read[VALUE_READ_ONLY]),
                                      ("editable", read[HAS_VALUE] and not read[VALUE_READ_ONLY])) if held}
    aria = dict(part.split("=", 1) for part in str(read[ARIA_PROPERTIES] or "").lower().split(";") if "=" in part)
    if aria.get("busy") == "true":
        states.add("busy")
    unread = {word for word, told in (("expanded", read[CAN_EXPAND]), ("busy", "busy" in aria)) if not told}
    return states, unread


class Window:
    def __init__(self) -> None:
        setattr(sys, "coinit_flags", 0)
        self.screen = Screen()
        client: Any = importlib.import_module("comtypes.client")
        comtypes: Any = importlib.import_module("comtypes")
        self.refusals: tuple[type[BaseException], ...] = (comtypes.COMError, OSError)
        client.GetModule("UIAutomationCore.dll")
        self.uia: Any = importlib.import_module("comtypes.gen.UIAutomationClient")
        self.client: Any = client.CreateObject("{e22ad333-b25f-460c-83d0-0581107395c9}", interface=self.uia.IUIAutomation5)
        self.request = self.client.CreateCacheRequest()
        for known in READ:
            self.request.AddProperty(known)
        self.request.TreeFilter = self.client.RawViewCondition
        self.told = self.client.CreateCacheRequest()
        for known in (NAME, VALUE, LIVE):
            self.told.AddProperty(known)
        self.ear = ear(comtypes, self.uia)
        self.kept = self.ear.QueryInterface(self.uia.IUIAutomationEventHandler)
        self.listening = 0
        self.pid = 0
        self.elements: dict[tuple[int, ...], Any] = {}

    def attach(self, pid: int) -> None:
        self.pid = pid
        self.elements = {}

    def window(self) -> int:
        window = self.screen.window(self.pid)
        if window is None:
            raise LookupError("the app shows no window")
        return window

    def shown(self, focus: bool) -> list[int] | None:
        window = self.screen.window(self.pid)
        if window is None:
            return None
        self.listen(window)
        if focus:
            self.screen.focus(window)
        scale = self.screen.scale(window)
        return [round(side / scale) for side in self.screen.inside(window)]

    def listen(self, window: int) -> None:
        if window == self.listening:
            return
        self.client.RemoveAllEventHandlers()
        element = self.client.ElementFromHandle(window)
        self.client.AddAutomationEventHandler(LIVE_REGION_CHANGED, element, SUBTREE, self.told, self.ear)
        self.client.AddNotificationEventHandler(element, SUBTREE, self.told, self.ear)
        self.listening = window

    def resize(self, width: int, height: int) -> None:
        self.screen.resize(self.window(), width, height)

    def heard(self) -> list[list[Any]]:
        heard, self.ear.heard = self.ear.heard, []
        return heard

    def tree(self) -> list[dict[str, Any]]:
        window = self.screen.window(self.pid)
        if window is None:
            return []
        self.request.TreeScope = SUBTREE
        scale = self.screen.scale(window)
        self.elements = {}
        nodes: list[dict[str, Any]] = []
        waiting: list[tuple[tuple[int, ...], Any]] = [((0,), self.client.ElementFromHandleBuildCache(window, self.request))]
        while waiting:
            path, element = waiting.pop()
            read = {known: element.GetCachedPropertyValue(known) for known in READ}
            if read[CONTROL] == TITLE_BAR:
                continue
            self.elements[path] = element
            nodes.append(described(path, read, scale))
            children = element.GetCachedChildren()
            count = children.Length if children else 0
            waiting += [((*path, at), children.GetElement(at)) for at in reversed(range(count))]
        return nodes

    def node(self, path: list[int], wanted: str) -> Any:
        element = self.elements.get(tuple(path))
        if element is None or (wanted and element.CurrentAutomationId != wanted):
            raise LookupError(f"the node at {path} is no longer {wanted!r}")
        return element

    def act(self, path: list[int], wanted: str) -> bool:
        element = self.node(path, wanted)
        for offered, (pattern, interface, verb) in PATTERNS.items():
            if not element.GetCurrentPropertyValue(offered):
                continue
            held = element.GetCurrentPattern(pattern).QueryInterface(getattr(self.uia, interface))
            if verb == "Expand" and held.CurrentExpandCollapseState:
                verb = "Collapse"
            getattr(held, verb)()
            return True
        return False

    def focus(self, path: list[int], wanted: str) -> bool:
        self.node(path, wanted).SetFocus()
        return True

    def in_front(self) -> None:
        """Refuses input while another window has the keyboard, so nothing is typed into what the person keeps open."""
        if self.screen.user.GetForegroundWindow() != self.window():
            raise LookupError("another window took the keyboard from the app")

    def type(self, text: str) -> None:
        self.in_front()
        self.screen.type(text)

    def keys(self, combo: str) -> None:
        self.in_front()
        self.screen.combo(combo)

    def hold(self, names: list[str], down: bool) -> None:
        if down:
            self.in_front()
        self.screen.hold(names, down)

    def point(self, x: int, y: int, hold: bool | None) -> None:
        if hold:
            self.in_front()
        scale = self.screen.scale(self.window())
        self.screen.point(round(x * scale), round(y * scale), hold)

    def wheel(self, x: int, y: int, notches: int) -> None:
        self.in_front()
        self.point(x, y, None)
        self.screen.wheel(notches)


def described(path: tuple[int, ...], read: dict[int, Any], scale: float) -> dict[str, Any]:
    states, unread = states_of(read)
    left, top, width, height = read[BOX] or (0, 0, 0, 0)
    return {"path": list(path), "id": read[AUTOMATION_ID] or "", "name": read[NAME] or "", "role": role_of(read),
            "description": read[DESCRIPTION] or read[HELP] or "", "text": (read[VALUE] or "") if read[HAS_VALUE] and not read[IS_PASSWORD] else "",
            "box": [round(side / scale) for side in (left, top, left + width, top + height)],
            "states": sorted(states), "unread": sorted(unread), "actions": [verb for offered, (_, _, verb) in PATTERNS.items() if read[offered]]}


def ear(comtypes: Any, uia: Any) -> Any:
    """What Windows calls each time the app tells a screen reader something."""

    class Ear(comtypes.COMObject):
        _com_interfaces_ = [uia.IUIAutomationEventHandler, uia.IUIAutomationNotificationEventHandler]

        def __init__(self) -> None:
            super().__init__()
            self.heard: list[list[Any]] = []

        def HandleAutomationEvent(self, sender: Any, event: int) -> None:
            urgency = sender.GetCachedPropertyValue(LIVE)
            if urgency:
                self.heard.append([sender.CachedName or str(sender.GetCachedPropertyValue(VALUE) or ""), int(urgency)])

        def HandleNotificationEvent(self, sender: Any, kind: int, processing: int, text: str, activity: str) -> None:
            self.heard.append([text or "", 2 if processing in URGENT_NOTICES else 1])

    return Ear()
