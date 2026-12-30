"""Tests for Jetpack Compose Material 3 Android Button and OutlinedTextField matching in `Device`."""

from __future__ import annotations

from ostler.book.device import Device
from ostler.book.nodes import Node
from ostler.book.screen import Component


class _FakeDevice(Device):
    """In-memory Android `Device` with a canned node tree and recorded adb calls."""

    def __init__(self, screen: list[Node]) -> None:
        self.app_id = "com.acme.app"
        self.lang = ""
        self.serial = "emulator-5554"
        self.timeout = 0.2
        self._nodes = screen
        self.adb_calls: list[tuple[str, ...]] = []

    def nodes(self) -> list[Node]:
        return list(self._nodes)

    def adb(self, *args: str, timeout: float = 120) -> str:
        self.adb_calls.append(args)
        if args[:2] == ("shell", "dumpsys"):
            return "mInputShown=false"
        if args[:3] == ("shell", "input", "text"):
            # Simulate typed text landing in the focused EditText (masked for Password)
            typed = args[3].strip("'").replace("%s", " ")
            self._nodes = [
                Node(n.id, n.names, n.kind, n.box, n.enabled, "\u2022" * len(typed) if n.id == "pw" else typed)
                if n.kind == "EditText" and n.id == self._focused
                else n
                for n in self._nodes
            ]
        return ""

    def tap(self, node: Node) -> None:
        self._focused = node.id
        super().tap(node)


def _btn(label: str) -> Component:
    return Component(None, "button", label={"": label})


def _field(label: str) -> Component:
    return Component(None, "field", label={"": label})


def test_compose_button_matches_child_textview_and_prefers_button_over_heading() -> None:
    root = Node("", (), "View", (0, 0, 1080, 2400), True, "")
    heading = Node("", ("Sign in",), "TextView", (100, 200, 980, 280), True, "Sign in")
    dev_btn_box = Node("", (), "View", (100, 600, 980, 720), True, "")
    dev_btn_label = Node("", ("DEV • Sign in with local test account",), "TextView", (180, 630, 900, 690), True, "DEV • Sign in with local test account")
    confirm_box = Node("", (), "Button", (600, 1200, 980, 1320), True, "")
    confirm_label = Node("", ("Sign in",), "TextView", (700, 1230, 880, 1290), True, "Sign in")
    screen = [root, heading, dev_btn_box, dev_btn_label, confirm_box, confirm_label]
    device = _FakeDevice(screen)

    # Standalone Compose View+TextView button matches its TextView label
    found_dev = device.match(screen, _btn("DEV • Sign in with local test account"))
    assert found_dev == dev_btn_label
    assert device.plays(dev_btn_label, _btn("DEV • Sign in with local test account"))

    # When a dialog heading and a Button share the same text ("Sign in"), the Button's TextView wins
    found_confirm = device.match(screen, _btn("Sign in"))
    assert found_confirm == confirm_label

    # Native Button carrying text directly still wins over any TextView
    native_btn = Node("", ("Sign in",), "Button", (600, 1400, 980, 1520), True, "Sign in")
    assert device.match([root, heading, native_btn], _btn("Sign in")) == native_btn


def test_compose_outlined_text_field_matches_enclosing_edittext_and_fills_email_and_password() -> None:
    root = Node("", (), "View", (0, 0, 1080, 2400), True, "")
    email_edit = Node("email", (), "EditText", (100, 400, 980, 540), True, "")
    email_lbl = Node("", ("Email",), "TextView", (140, 430, 320, 490), True, "Email")
    pw_edit = Node("pw", (), "EditText", (100, 600, 980, 740), True, "")
    # Floating label straddling the top outline border of OutlinedTextField
    pw_lbl = Node("", ("Password",), "TextView", (140, 590, 360, 630), True, "Password")
    screen = [root, email_edit, email_lbl, pw_edit, pw_lbl]
    device = _FakeDevice(screen)

    assert device.match(screen, _field("Email")) == email_edit
    assert device.match(screen, _field("Password")) == pw_edit

    device.fill(_field("Email"), "member-123@example.com")
    assert ("shell", "input", "text", "member-123@example.com") in device.adb_calls

    # Masked password field (bullet glyphs matching length) succeeds cleanly without false retry failure
    device.fill(_field("Password"), "p@ss!word1")
    assert ("shell", "input", "text", "'p@ss!word1'") in device.adb_calls
