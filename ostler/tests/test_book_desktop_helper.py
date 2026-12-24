"""The desktop helper's read of a window, against a fake accessibility bus. The real binding lives on the system Python."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import types
from collections import deque
from typing import Any, Callable

import pytest

from ostler.book.desktop import accessible
from ostler.book.desktophelper import x11
from ostler.book.desktopsession.session import HELPER
from ostler.servicebook.windows import ROLE_OF

APP = ":1.7"
ROOT = "/org/a11y/atspi/accessible/root"
NOTHING = "/org/a11y/atspi/null"
PID = 4242
BUTTON = 43
FRAME = 23
ALERT = 2
OPTION = 3
PICK_LIST = 4
PLAIN_LIST = 5
ENTRY = 6
STATE_WORDS = ("ACTIVE", "ARMED", "BUSY", "CHECKED", "EDITABLE", "EXPANDED", "FOCUSED", "SELECTED", "ENABLED", "SENSITIVE", "SHOWING",
               "READ_ONLY", "INDETERMINATE", "PRESSED", "INVALID_ENTRY", "EXPANDABLE")
ENABLED = [1 << 8, 0]


class Refused(Exception):
    pass


class Answer:
    """A value as the binding hands it over, with the shape the real app answers it in."""

    def __init__(self, value: Any, boxed: bool = False, words: bool = False) -> None:
        self.value = value
        self.boxed = boxed
        self.words = words

    def get_type_string(self) -> str:
        if self.boxed:
            return "v"
        if isinstance(self.value, dict):
            return "a{ss}" if self.words else "a{sv}"
        return "as" if isinstance(self.value, list) and self.value and isinstance(self.value[0], str) else "?"

    def get_child_value(self, _at: int) -> Answer:
        return self

    def get_variant(self) -> Answer:
        return Answer(self.value)

    def get_strv(self) -> list[str]:
        return self.value

    def get_string(self) -> str:
        return self.value

    def lookup_value(self, key: str, _shape: Any) -> Answer | None:
        return Answer(self.value[key]) if key in self.value else None

    def unpack(self) -> Any:
        return self.value


class Bus:
    """Answers each call from the nodes the test holds. A turn is one run of requests sent before an answer is read."""

    def __init__(self, nodes: dict[str, dict[str, Any]]) -> None:
        self.nodes = nodes
        self.pending: deque[tuple[Callable[..., None], Any, int]] = deque()
        self.turns = 0
        self.asked: list[tuple[str, str]] = []
        self.sending = False

    def call(self, name: str, path: str, interface: str, method: str, arguments: Any, *rest: Any) -> None:
        self.turns += not self.sending
        self.sending = True
        self.asked.append((path, method))
        self.pending.append((rest[-2], (name, path, interface.rsplit(".", 1)[1], method, arguments), rest[-1]))

    def call_finish(self, asked: Any) -> Any:
        return Answer(self.answer(*asked), boxed=asked[3] == "Get", words=asked[3] == "GetAttributes")

    def iteration(self, _block: bool) -> None:
        self.sending = False
        answered, asked, at = self.pending.popleft()
        answered(self, asked, at)

    def answer(self, name: str, path: str, interface: str, method: str, arguments: Any) -> Any:
        if method == "GetConnectionUnixProcessID":
            return PID if arguments == (APP,) else 1
        if name == "org.a11y.atspi.Registry":
            return [(":1.3", ROOT), (APP, ROOT)]
        if method == "GetItems":
            return self.items()
        node = self.nodes[path]
        if method in node.get("refuses", ()):
            raise Refused
        answers = {"GetAll": {"AccessibleId": path, "Name": node.get("name", "")}, "GetRole": node.get("role", BUTTON), "GetState": node.get("state", ENABLED),
                   "GetChildren": [(APP, child) for child in node.get("children", ())], "GetExtents": (1, 2, 30, 40),
                   "GetText": node.get("text", "")[slice(*arguments)] if method == "GetText" else "", "GetName": "click", "GetAttributes": node.get("attributes", {}),
                   "GetInterfaces": ["org.a11y.atspi." + kind for kind in node.get("offers", ("Component",))]}
        held = {"CharacterCount": len(node.get("text", "")), "NActions": 1, "CurrentValue": 0.5}
        return held[arguments[1]] if method == "Get" else answers[method]

    def items(self) -> list[tuple[Any, ...]]:
        """Every node as a toolkit gives them all at once, for a test that says its toolkit does."""
        if not self.nodes[ROOT].get("lists_all"):
            raise Refused
        return [((APP, path), (APP, ROOT), (APP, ROOT), 0, len(node.get("children", ())),
                 ["org.a11y.atspi." + kind for kind in node.get("offers", ("Component",))], "", node.get("role", BUTTON), "", ENABLED)
                for path, node in self.nodes.items()]


def loaded(monkeypatch: pytest.MonkeyPatch, bus: Bus) -> Any:
    states = types.SimpleNamespace(**{name: at for at, name in enumerate(STATE_WORDS)})
    modules = {
        "desktophelper_x11": x11,
        "gi": types.SimpleNamespace(require_version=lambda *_: None),
        "gi.repository.Atspi": types.SimpleNamespace(CoordType=types.SimpleNamespace(WINDOW=1), StateType=states, Role=int,
                                                     role_get_name=lambda role: {BUTTON: "push button", FRAME: "frame", ALERT: "alert", OPTION: "list item",
                                                                                  PICK_LIST: "list box", PLAIN_LIST: "list", ENTRY: "entry"}[role]),
        "gi.repository.Gio": types.SimpleNamespace(DBusCallFlags=types.SimpleNamespace(NONE=0)),
        "gi.repository.GLib": types.SimpleNamespace(Error=Refused, Variant=lambda _shape, values: values,
                                                    MainContext=types.SimpleNamespace(default=lambda: bus)),
    }
    monkeypatch.setattr("importlib.import_module", modules.__getitem__)
    spec = importlib.util.spec_from_file_location("desktophelper_linux", HELPER.with_name("linux.py"))
    assert spec is not None and spec.loader is not None
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


ALONE = """
import runpy, sys
from unittest.mock import MagicMock
for name in ("gi", "gi.repository", "gi.repository.Atspi", "gi.repository.Gio", "gi.repository.GLib"):
    sys.modules[name] = MagicMock()
helper = runpy.run_path(sys.argv[1])
*_, system = map(helper["system_module"], helper["SYSTEMS"]["linux"])
print(system.Window.__name__)
"""


def test_the_linux_helper_loads_its_own_modules_on_an_isolated_python() -> None:
    ran = subprocess.run([sys.executable, "-I", "-c", ALONE, str(HELPER)], capture_output=True, text=True, check=False, timeout=60)
    assert ran.stdout.strip() == "Window", ran.stderr


def read(monkeypatch: pytest.MonkeyPatch, nodes: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Bus]:
    bus = Bus(nodes)
    helper = loaded(monkeypatch, bus)
    reader = helper.Reader.__new__(helper.Reader)
    reader.bus = bus
    return reader.window(PID, (100, 200)), bus


def test_what_linux_calls_an_alert_is_the_dialog_that_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": ["/ask"]}, "/ask": {"name": "Delete it?", "role": ALERT}}

    (_, ask), _ = read(monkeypatch, nodes)

    assert ROLE_OF[ask["role"]] == "alertdialog"


def test_a_node_is_read_with_its_place_its_names_its_box_and_what_it_offers(monkeypatch: pytest.MonkeyPatch) -> None:
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": [NOTHING, "/go"]},
             "/go": {"name": "Go", "text": "Go now", "offers": ("Component", "Text", "Action", "Value")}}

    (window, go), _ = read(monkeypatch, nodes)

    assert window == {"path": [0], "id": "/window", "name": "", "role": "frame", "description": "", "placeholder": "", "box": (101, 202, 131, 242),
                      "text": "", "value": None, "states": ["enabled"], "unread": ["busy", "expanded"], "actions": []}
    assert go == {**window, "path": [0, 1], "id": "/go", "role": "push button", "name": "Go", "text": "Go now", "value": 0.5, "actions": ["click"]}


def test_a_box_to_write_in_is_read_with_the_text_it_shows_while_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    editable = [1 << STATE_WORDS.index("EDITABLE"), 0]
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": ["/box"]},
             "/box": {"name": "Commands", "role": ENTRY, "state": editable, "attributes": {"placeholder-text": "Type a command"}}}

    (_, box), bus = read(monkeypatch, nodes)

    node = accessible(box)
    assert (node.hint, node.names) == ("Type a command", ("Commands",))
    assert [path for path, method in bus.asked if method == "GetAttributes"] == ["/box"]


def test_a_button_that_offers_no_press_reads_disabled_when_its_toolkit_calls_it_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": ["/checking", "/go"]},
             "/checking": {"name": "Checking"}, "/go": {"name": "Go", "offers": ("Component", "Action")}}

    (window, checking, go), _ = read(monkeypatch, nodes)

    assert [node["states"] for node in (window, checking, go)] == [["enabled"], ["disabled", "enabled"], ["enabled"]]


def test_an_option_that_offers_no_press_reads_disabled_and_a_line_of_a_plain_list_does_not(monkeypatch: pytest.MonkeyPatch) -> None:
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": ["/statuses", "/lines"]},
             "/statuses": {"role": PICK_LIST, "children": ["/saving", "/free"]}, "/lines": {"role": PLAIN_LIST, "children": ["/line"]},
             "/saving": {"role": OPTION}, "/free": {"role": OPTION, "offers": ("Component", "Action")}, "/line": {"role": OPTION}}

    (_, _, saving, free, _, line), _ = read(monkeypatch, nodes)

    assert ["disabled" in node["states"] for node in (saving, free, line)] == [True, False, False]


def test_a_node_whose_toolkit_tells_neither_busy_nor_that_it_can_expand_leaves_both_unread(monkeypatch: pytest.MonkeyPatch) -> None:
    can_expand, busy = 1 << 15, 1 << 2
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": ["/silent", "/closed", "/working"]},
             "/silent": {}, "/closed": {"state": [can_expand, 0]}, "/working": {"state": [busy, 0]}}

    (_, silent, closed, working), _ = read(monkeypatch, nodes)

    assert [node["unread"] for node in (silent, closed, working)] == [["busy", "expanded"], ["busy"], ["expanded"]]


def test_a_node_that_leaves_during_the_read_is_left_out_with_what_it_held(monkeypatch: pytest.MonkeyPatch) -> None:
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"children": ["/gone", "/stays"]},
             "/gone": {"children": ["/below"], "refuses": ("GetExtents",)}, "/below": {}, "/stays": {}}

    read_nodes, _ = read(monkeypatch, nodes)

    assert [node["id"] for node in read_nodes] == ["/window", "/stays"]


def test_a_toolkit_that_tells_all_its_nodes_at_once_is_asked_two_things_of_each_row(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [f"/row{at}" for at in range(3)]
    nodes = {ROOT: {"children": ["/window"]}, "/window": {"role": FRAME, "children": rows}, **{row: {"name": row} for row in rows}}
    asked_of_each, _ = read(monkeypatch, nodes)

    told_at_once, bus = read(monkeypatch, {**nodes, ROOT: {**nodes[ROOT], "lists_all": True}})

    assert told_at_once == asked_of_each
    assert [method for path, method in bus.asked if path == "/row1"] == ["GetAll", "GetExtents"]


def test_the_turns_of_a_read_do_not_grow_with_the_rows_of_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    def rows(count: int) -> Bus:
        names = [f"/row{at}" for at in range(count)]
        return read(monkeypatch, {ROOT: {"children": ["/window"]}, "/window": {"children": names}, **{name: {} for name in names}})[1]

    few, many = rows(2), rows(400)

    assert many.turns == few.turns


def test_the_ear_hands_over_every_announcement_that_reached_it_once(monkeypatch: pytest.MonkeyPatch) -> None:
    helper = loaded(monkeypatch, Bus({}))
    registered: list[str] = []
    waiting = [types.SimpleNamespace(any_data="Saved", detail1=1), types.SimpleNamespace(any_data="No", detail1=2)]
    listening: list[Callable[[Any], None]] = []

    def listen(hear: Callable[[Any], None]) -> Any:
        listening.append(hear)
        return types.SimpleNamespace(register=registered.append)

    def iteration(_block: bool) -> bool:
        if waiting:
            listening[0](waiting.pop(0))
            return True
        return False

    monkeypatch.setattr(helper.Atspi, "EventListener", types.SimpleNamespace(new=listen), raising=False)
    monkeypatch.setattr(helper.GLib.MainContext, "default", lambda: types.SimpleNamespace(iteration=iteration))
    ear = helper.Ear()

    assert registered == ["object:announcement"]
    assert ear.taken() == [["Saved", 1], ["No", 2]]
    assert ear.taken() == []


NAMES_X_KNOWS = {"slash": 47, "Shift_L": 50, "Control_L": 37, "k": 107, "question": 63}
KEYCODES = {0: 8, 47: 61, 63: 61, 50: 50, 37: 37, 107: 45}


def struck(monkeypatch: pytest.MonkeyPatch, combo: str) -> list[int]:
    """The keycodes a display was told go down. As the real one does, it answers an unknown name with 0 and gives 0 a key all the same."""
    x, down = x11.X.__new__(x11.X), list[int]()
    names = types.SimpleNamespace(XStringToKeysym=lambda name: NAMES_X_KNOWS.get(name.decode(), 0),
                                  XKeysymToKeycode=lambda _display, sym: KEYCODES[sym], XSync=lambda *_: None)
    keys = types.SimpleNamespace(XTestFakeKeyEvent=lambda _display, code, press, _time: down.append(code) if press else None)
    for name, library in {"display": None, "x11": names, "xtst": keys}.items():
        monkeypatch.setattr(x, name, library, raising=False)
    x.combo(combo)
    return down


@pytest.mark.parametrize(("combo", "codes"), [("/", [61]), ("?", [50, 61]), ("ctrl+/", [37, 61]), ("ctrl+k", [37, 45])])
def test_a_key_is_pressed_by_the_name_the_display_has_for_it(monkeypatch: pytest.MonkeyPatch, combo: str, codes: list[int]) -> None:
    assert struck(monkeypatch, combo) == codes


def test_a_key_the_display_has_no_name_for_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="no key for 'é'"):
        struck(monkeypatch, "é")


@pytest.mark.parametrize(("notches", "button"), [(2, 5), (-2, 4)])
def test_a_wheel_turn_on_linux_presses_the_button_x_keeps_for_that_way(monkeypatch: pytest.MonkeyPatch, notches: int, button: int) -> None:
    x, sent, moved = x11.X.__new__(x11.X), list[tuple[int, int]](), list[Any]()
    monkeypatch.setattr(x, "display", None, raising=False)
    monkeypatch.setattr(x, "point", lambda *told: moved.append(told), raising=False)
    monkeypatch.setattr(x, "x11", types.SimpleNamespace(XSync=lambda *_: None), raising=False)
    monkeypatch.setattr(x, "xtst", types.SimpleNamespace(XTestFakeButtonEvent=lambda _d, which, down, _t: sent.append((which, down))), raising=False)

    x.wheel(30, 40, notches)

    assert moved == [(30, 40, None)]
    assert sent == [(button, 1), (button, 0)] * 2
