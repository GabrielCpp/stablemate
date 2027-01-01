"""Tests for Jetpack Compose Material 3 Android Button and OutlinedTextField matching in `Device`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler.book import device as device_mod
from ostler.book.device import Device, joined
from ostler.book.labels import T
from ostler.book.nodes import Node, nodes_of
from ostler.book.screen import Component
from ostler.servicebook.scrolling import of_app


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
    return Component(None, "button", label=T(label))


def _field(label: str) -> Component:
    return Component(None, "field", label=T(label))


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


def test_system_autofill_and_floating_toolbar_overlays_are_filtered_without_hiding_app_labels() -> None:
    """Transient Android Autofill / floating toolbar overlays are dropped; overlapping or identically named app labels stay."""
    hierarchy = {
        "children": [
            {
                "attributes": {"bounds": "[0,0][1080,2400]", "class": "android.view.View"},
                "children": [
                    # App label sitting geometrically underneath the floating popup bounds
                    {"attributes": {"text": "Display name", "bounds": "[420,520][680,580]", "class": "android.widget.TextView"}},
                    # Real app label literally named "Autofill" (no system resource-id) must NOT be hidden
                    {"attributes": {"text": "Autofill", "bounds": "[80,1400][400,1480]", "class": "android.widget.TextView", "resource-id": "com.acme.app:id/autofill_label"}},
                ],
            },
            # Android floating text-action toolbar popup with child Autofill/Paste chips (one without resource-id)
            {
                "attributes": {"bounds": "[400,500][720,620]", "class": "android.widget.LinearLayout", "resource-id": "android:id/floating_popup_container"},
                "children": [
                    {"attributes": {"text": "Autofill", "bounds": "[410,510][560,610]", "class": "android.widget.TextView", "resource-id": "android:id/floating_toolbar_menu_item_text"}},
                    {"attributes": {"text": "Paste", "bounds": "[560,510][710,610]", "class": "android.widget.TextView"}},
                ],
            },
            # Android framework Autofill dataset picker
            {
                "attributes": {"bounds": "[100,700][980,900]", "class": "android.widget.FrameLayout", "resource-id": "android:id/autofill_dataset_picker"},
                "children": [
                    {"attributes": {"text": "Autofill with Google", "bounds": "[120,720][960,880]", "class": "android.widget.TextView"}},
                ],
            },
            # GMS Autofill overlay
            {
                "attributes": {"text": "Save password?", "bounds": "[0,1800][1080,2300]", "class": "android.widget.LinearLayout", "resource-id": "com.google.android.gms:id/autofill_save"},
            },
        ]
    }
    parsed = nodes_of(json.dumps(hierarchy))
    assert [name for node in parsed for name in node.names] == ["Display name", "Autofill"]

    # Flat list passed to of_app also drops system overlay nodes while preserving underlying app views
    flat = [
        Node("", ("Display name",), "TextView", (420, 520, 680, 580), True, "Display name"),
        Node("android:id/floating_popup_container", (), "LinearLayout", (400, 500, 720, 620), True, ""),
        Node("android:id/floating_toolbar_menu_item_text", ("Autofill",), "TextView", (410, 510, 560, 610), True, "Autofill"),
        Node("android:id/autofill_dataset_picker", ("Saved account",), "TextView", (100, 700, 980, 900), True, "Saved account"),
        Node("com.acme.app:id/autofill_label", ("Autofill",), "TextView", (80, 1400, 400, 1480), True, "Autofill"),
    ]
    assert [name for node in of_app(flat) for name in node.names] == ["Display name", "Autofill"]


def test_joined_moves_single_segment_directly(tmp_path: Path) -> None:
    seg = tmp_path / "run-001.mp4"
    seg.write_bytes(b"single-segment-mp4")
    target = tmp_path / "run.mp4"

    joined([seg], str(target))

    assert target.read_bytes() == b"single-segment-mp4"
    assert not seg.exists()


def test_joined_concats_multiple_segments_when_ffmpeg_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seg1 = tmp_path / "run-001.mp4"
    seg2 = tmp_path / "run-002.mp4"
    seg1.write_bytes(b"part-one")
    seg2.write_bytes(b"part-two-longer")
    target = tmp_path / "run.mp4"
    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        Path(cmd[-1]).write_bytes(b"joined-mp4")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(device_mod.shutil, "which", lambda name: "/usr/local/bin/ffmpeg" if name == "ffmpeg" else None)
    monkeypatch.setattr(device_mod.subprocess, "run", fake_run)

    joined([seg1, seg2], str(target))

    assert len(seen) == 1
    assert seen[0][0] == "/usr/local/bin/ffmpeg"
    assert "-f" in seen[0] and "concat" in seen[0]
    assert target.read_bytes() == b"joined-mp4"
    assert not (tmp_path / "run.mp4.list").exists()


def test_joined_falls_back_to_largest_non_empty_segment_without_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small = tmp_path / "run-001.mp4"
    largest = tmp_path / "run-002.mp4"
    empty = tmp_path / "run-003.mp4"
    small.write_bytes(b"short")
    largest.write_bytes(b"largest-real-recording-payload")
    empty.write_bytes(b"")
    target = tmp_path / "run.mp4"

    monkeypatch.setattr(device_mod.shutil, "which", lambda _name: None)

    joined([small, largest, empty], str(target))

    assert target.read_bytes() == b"largest-real-recording-payload"
    assert not largest.exists()

    # All-empty edge case falls back to paths[-1] cleanly without error
    e1 = tmp_path / "zero-001.mp4"
    e2 = tmp_path / "zero-002.mp4"
    e1.write_bytes(b"")
    e2.write_bytes(b"")
    zero_target = tmp_path / "zero.mp4"

    joined([e1, e2], str(zero_target))

    assert zero_target.is_file()
    assert not e2.exists()
