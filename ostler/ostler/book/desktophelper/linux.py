"""The window of a Linux app, read off the AT-SPI bus and driven through X11. It runs on the system Python."""

from __future__ import annotations

import importlib
from typing import Any

gi: Any = importlib.import_module("gi")
gi.require_version("Atspi", "2.0")
Atspi: Any = importlib.import_module("gi.repository.Atspi")
Gio: Any = importlib.import_module("gi.repository.Gio")
GLib: Any = importlib.import_module("gi.repository.GLib")
x11: Any = importlib.import_module("desktophelper_x11")

Address = tuple[str, str]
Placed = tuple[list[int], Address]
Refusals = tuple[type[BaseException], ...]
Call = tuple[Address, str, str, Any]

ACCESSIBLE = "org.a11y.atspi.Accessible"
ACTION = "org.a11y.atspi.Action"
CACHE = "org.a11y.atspi.Cache"
COMPONENT = "org.a11y.atspi.Component"
TEXT = "org.a11y.atspi.Text"
VALUE = "org.a11y.atspi.Value"
PROPERTIES = "org.freedesktop.DBus.Properties"
BUS = "org.freedesktop.DBus"
REGISTRY = "org.a11y.atspi.Registry"
ROOT = "/org/a11y/atspi/accessible/root"
NOTHING = "/org/a11y/atspi/null"
UNTOLD = (None, None, None, None)
BATCH = 500
STATES = {"enabled": "ENABLED", "sensitive": "SENSITIVE", "focused": "FOCUSED", "checked": "CHECKED", "selected": "SELECTED",
          "expanded": "EXPANDED", "editable": "EDITABLE", "showing": "SHOWING", "read-only": "READ_ONLY", "indeterminate": "INDETERMINATE",
          "pressed": "PRESSED", "invalid": "INVALID_ENTRY", "busy": "BUSY"}
PRESSED = {"push button", "button"}
OPTION, PICK_LIST = "list item", "list box"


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
        told = self.told(level[0][1][0]) if level else {}
        while level:
            below: list[Placed] = []
            for start in range(0, len(level), BATCH):
                batch = level[start:start + BATCH]
                held_by = [[] if told.get(address, UNTOLD)[0] == 0 else None for _, address in batch]
                children = self.completed([address for _, address in batch], held_by, "GetChildren")
                below += [([*path, at], child) for (path, _), held in zip(batch, children, strict=True)
                          for at, child in enumerate(held or []) if child[1] != NOTHING]
            level = []
            for start in range(0, len(below), BATCH):
                batch = below[start:start + BATCH]
                for placed, node in zip(batch, self.described(batch, origin, told), strict=True):
                    if node is not None:
                        found.append(node)
                        level.append(placed)
        roles = {tuple(node["path"]): node["role"] for node in found}
        return [unpicked(node, roles.get(tuple(node["path"][:-1]), "")) for node in sorted(found, key=lambda node: node["path"])]

    def told(self, app: str) -> dict[Address, tuple[Any, ...]]:
        """The child count, the role, the states and the interfaces of every node, which most toolkits give in one answer.
        A toolkit that gives none leaves this empty, and each node is asked."""
        items = self.ask([((app, "/org/a11y/atspi/cache"), CACHE, "GetItems", None)])[0] or []
        return {item[0]: (item[4], item[7], item[9], item[5]) for item in items if len(item) == 10}

    def completed(self, nodes: list[Address], told: list[Any], method: str) -> list[Any]:
        """`told` with the answer to `method` of each node it holds None for."""
        asked = [at for at, value in enumerate(told) if value is None]
        for at, answer in zip(asked, self.ask([(nodes[at], ACCESSIBLE, method, None) for at in asked]), strict=True):
            told[at] = answer
        return told

    def described(self, placed: list[Placed], origin: tuple[int, int], told: dict[Address, tuple[Any, ...]]) -> list[dict[str, Any] | None]:
        """Each node as the driver reads it, or None for one that left the window and answered only some of the calls."""
        nodes = [address for _, address in placed]
        every = GLib.Variant("(s)", (ACCESSIBLE,))
        properties = self.ask([(node, PROPERTIES, "GetAll", every) for node in nodes])
        roles, states, offers = (self.completed(nodes, [told.get(node, UNTOLD)[at] for node in nodes], method)
                                 for at, method in ((1, "GetRole"), (2, "GetState"), (3, "GetInterfaces")))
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
        written = [at for at, state in enumerate(states) if state is not None and holds(state, "EDITABLE")]
        attributes = dict(zip(written, self.ask([(nodes[at], ACCESSIBLE, "GetAttributes", None) for at in written]), strict=True))
        read: list[dict[str, Any] | None] = []
        for at, (path, _) in enumerate(placed):
            role = role_of(roles[at])
            actions = [next(names) for _ in range(counts[at] or 0)]
            if None in (properties[at], roles[at], states[at], offers[at], boxes[at], lengths[at], texts[at], counts[at], *actions):
                read.append(None)
                continue
            x, y, width, height = boxes[at]
            read.append({"path": path, "id": properties[at].get("AccessibleId") or "", "name": properties[at].get("Name") or "",
                         "role": role, "description": properties[at].get("Description") or "",
                         "placeholder": (attributes.get(at) or {}).get("placeholder-text", ""),
                         "box": (x + origin[0], y + origin[1], x + origin[0] + width, y + origin[1] + height), "text": texts[at],
                         "value": values[at], **states_of(states[at], role, actions),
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


def role_of(told: int | None) -> str:
    """The word for what the node is. AT-SPI calls an alert `notification`, and keeps `alert` for the dialog that asks."""
    name = "" if told is None else Atspi.role_get_name(Atspi.Role(told)) or ""
    return "alert dialog" if name == "alert" else name


def states_of(words: list[int], role: str, actions: list[str]) -> dict[str, list[str]]:
    """The states a node tells and the ones its app tells nothing of. A button that offers no press is `disabled`: some
    toolkits drop its press and still call it enabled. A node silent on busy, or on whether it can expand, leaves that unread."""
    told = {word for word, state in STATES.items() if holds(words, state)} | ({"disabled"} if role in PRESSED and not actions else set())
    return {"states": sorted(told), "unread": sorted({"busy", *(() if holds(words, "EXPANDABLE") else ("expanded",))} - told)}


def unpicked(node: dict[str, Any], holder: str) -> dict[str, Any]:
    """The node as read, `disabled` too when it is an option of a list to pick from and offers no press. A toolkit tells a
    disabled option as a plain line, so the list that holds it says which of the two it is."""
    if node["role"] != OPTION or holder != PICK_LIST or node["actions"]:
        return node
    return {**node, "states": sorted({*node["states"], "disabled"})}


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


class Window:
    refusals: Refusals = (GLib.Error,)

    def __init__(self) -> None:
        self.x = x11.X()
        self.reader = Reader()
        self.ear = Ear()
        self.pid = 0

    def attach(self, pid: int) -> None:
        self.pid = pid

    def app(self) -> Any:
        desktop = Atspi.get_desktop(0)
        for app in (desktop.get_child_at_index(at) for at in range(desktop.get_child_count())):
            try:
                if app is not None and app.get_process_id() == self.pid:
                    return app
            except GLib.Error:
                continue
        raise LookupError(f"no application of process {self.pid} on the accessibility bus")

    def node(self, path: list[int], wanted: str) -> Any:
        node = self.app()
        for at in path:
            node = node.get_child_at_index(at)
            if node is None:
                raise LookupError(f"no node at {path}")
        if wanted and (node.get_accessible_id() or "") != wanted:
            raise LookupError(f"the node at {path} is no longer {wanted!r}")
        return node

    def shown(self, focus: bool) -> list[int] | None:
        window = self.x.window()
        if window is None:
            return None
        if focus:
            self.x.focus(window[0])
        return list(window[1:])

    def resize(self, width: int, height: int) -> None:
        window = self.x.window()
        if window is None:
            raise LookupError("the app shows no window to resize")
        self.x.resize(window[0], width, height)

    def heard(self) -> list[list[Any]]:
        return self.ear.taken()

    def tree(self) -> list[dict[str, Any]]:
        window = self.x.window()
        return self.reader.window(self.pid, self.x.origin(window[0])) if window is not None else []

    def act(self, path: list[int], wanted: str) -> bool:
        action = self.node(path, wanted).get_action_iface()
        return action is not None and action.get_n_actions() > 0 and bool(action.do_action(0))

    def focus(self, path: list[int], wanted: str) -> bool:
        return bool(self.node(path, wanted).get_component_iface().grab_focus())

    def type(self, text: str) -> None:
        self.x.type(text)

    def keys(self, combo: str) -> None:
        self.x.combo(combo)

    def hold(self, names: list[str], down: bool) -> None:
        self.x.hold(names, down)

    def point(self, x: int, y: int, hold: bool | None) -> None:
        self.x.point(x, y, hold)

    def wheel(self, x: int, y: int, notches: int) -> None:
        self.x.wheel(x, y, notches)
