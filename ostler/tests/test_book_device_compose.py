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
        if args == ("shell", "input", "keyevent", "67"):
            self._nodes = [
                Node(n.id, n.names, n.kind, n.box, n.enabled, "") if n.kind == "EditText" and n.id == self._focused else n
                for n in self._nodes
            ]
        if args[:3] == ("shell", "input", "text"):
            # Simulate typed text appending into the focused EditText (masked for Password)
            typed = args[3].strip("'").replace("%s", " ")
            self._nodes = [
                Node(n.id, n.names, n.kind, n.box, n.enabled, n.text + ("\u2022" * len(typed) if n.id == "pw" else typed))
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
    email_chunks = [c[3] for c in device.adb_calls if c[:3] == ("shell", "input", "text")]
    assert email_chunks == ["member-123@e", "xample.com"]

    # Masked 32-char password splits into 12-char chunks and verifies cleanly without drops
    device.adb_calls.clear()
    device.fill(_field("Password"), "Aa1-7H7lvEjrNc5BfWA3KJymJnMV4z5d")
    pw_chunks = [c[3] for c in device.adb_calls if c[:3] == ("shell", "input", "text")]
    assert pw_chunks == ["Aa1-7H7lvEjr", "Nc5BfWA3KJym", "JnMV4z5d"]


def test_dismiss_keyboard_waits_for_ime_hide_so_dialog_is_not_closed_by_double_back() -> None:
    """Filling Email then Password inside an AlertDialog must send only one KEYCODE_BACK per IME hide."""
    from ostler.servicebook.scrolling import Phone

    class _DialogPhone(Phone):
        def __init__(self, screen: list[Node]) -> None:
            self.app_id = "com.acme.app"
            self.lang = ""
            self.serial = "emulator-5554"
            self.timeout = 0.5
            self.down = 0
            self.left = []
            self.read = None
            self._nodes = screen
            self._focused = ""
            self.dialog_open = True
            self.ime_reads_left = 0
            self.back_count = 0

        def nodes(self) -> list[Node]:
            return list(self._nodes) if self.dialog_open else [self._nodes[0]]

        def tap(self, node: Node) -> None:
            self._focused = node.id
            super().tap(node)
            if node.kind == "EditText":
                # Opening the soft keyboard; after Back it takes 2 dumpsys polls to finish hiding
                self.ime_reads_left = 2

        def adb(self, *args: str, timeout: float = 120) -> str:
            if args[:2] == ("shell", "dumpsys"):
                if self.ime_reads_left > 0:
                    if self.back_count > 0:
                        self.ime_reads_left -= 1
                    return "mInputShown=true"
                return "mInputShown=false"
            if args == ("shell", "input", "keyevent", "67"):
                self._nodes = [
                    Node(n.id, n.names, n.kind, n.box, n.enabled, "") if n.kind == "EditText" and n.id == self._focused else n
                    for n in self._nodes
                ]
                return ""
            if args == ("shell", "input", "keyevent", "4"):
                self.back_count += 1
                if self.ime_reads_left <= 0 or self.back_count > 1:
                    # A second Back while hiding (or Back when already hidden) dismisses the AlertDialog!
                    self.dialog_open = False
                return ""
            if args[:3] == ("shell", "input", "text"):
                typed = args[3].strip("'").replace("%s", " ")
                self._nodes = [
                    Node(n.id, n.names, n.kind, n.box, n.enabled, n.text + ("\u2022" * len(typed) if n.id == "pw" else typed))
                    if n.kind == "EditText" and n.id == self._focused
                    else n
                    for n in self._nodes
                ]
                self.back_count = 0
            return ""

    root = Node("", (), "View", (0, 0, 1080, 2400), True, "")
    email_edit = Node("email", (), "EditText", (100, 400, 980, 540), True, "")
    email_lbl = Node("", ("Email",), "TextView", (140, 430, 320, 490), True, "Email")
    pw_edit = Node("pw", (), "EditText", (100, 600, 980, 740), True, "")
    pw_lbl = Node("", ("Password",), "TextView", (140, 630, 360, 690), True, "Password")
    phone = _DialogPhone([root, email_edit, email_lbl, pw_edit, pw_lbl])

    phone.fill(_field("Email"), "member-123@example.com")
    assert phone.dialog_open is True
    phone.fill(_field("Password"), "secret-pass")
    assert phone.dialog_open is True
