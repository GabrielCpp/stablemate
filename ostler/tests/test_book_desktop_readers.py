"""How the Windows and macOS window readers name what a node is and the states it holds, in the words a book uses."""

from __future__ import annotations

from typing import Any

from ostler.book.desktophelper import mac, windows


def uia(**held: Any) -> dict[int, Any]:
    read: dict[int, Any] = dict.fromkeys(windows.READ)
    read.update({windows.IS_ENABLED: True, windows.IS_OFFSCREEN: False})
    read.update({getattr(windows, name.upper()): value for name, value in held.items()})
    return read


def test_a_windows_password_field_is_password_text_whatever_its_control() -> None:
    assert windows.role_of(uia(control=50004, is_password=True)) == "password text"


def test_a_windows_aria_role_names_the_node_before_its_control_type() -> None:
    assert windows.role_of(uia(control=50033, aria_role="Checkbox")) == "check box"


def test_a_windows_button_that_toggles_is_a_toggle_button() -> None:
    assert windows.role_of(uia(control=50000, can_toggle=True)) == "toggle button"


def test_a_windows_ticked_box_is_checked_and_a_mixed_one_is_indeterminate() -> None:
    assert {"checked", "pressed"} <= windows.states_of(uia(can_toggle=True, toggled=1))[0]
    mixed = windows.states_of(uia(can_toggle=True, toggled=2))[0]
    assert "indeterminate" in mixed and "checked" not in mixed


def test_a_windows_node_that_cannot_expand_leaves_expanded_and_busy_unread() -> None:
    assert windows.states_of(uia())[1] == {"expanded", "busy"}


def test_a_windows_node_that_tells_it_is_busy_is_busy_and_read() -> None:
    states, unread = windows.states_of(uia(can_expand=True, expanded=1, aria_properties="busy=true;live=polite"))
    assert {"busy", "expanded"} <= states and not unread


def test_a_windows_field_is_editable_unless_its_value_is_read_only() -> None:
    assert "editable" in windows.states_of(uia(has_value=True, value_read_only=False))[0]
    assert "read-only" in windows.states_of(uia(has_value=True, value_read_only=True))[0]


def test_a_mac_secure_field_is_password_text() -> None:
    assert mac.role_of({"AXRole": "AXTextField", "AXSubrole": "AXSecureTextField"}, "panel") == "password text"


def test_a_mac_text_inside_a_list_is_a_list_item() -> None:
    assert mac.role_of({"AXRole": "AXStaticText"}, "list") == "list item"
    assert mac.role_of({"AXRole": "AXStaticText"}, "panel") != "list item"


def test_a_mac_box_ticked_or_mixed_is_checked_or_indeterminate() -> None:
    assert {"checked", "pressed"} <= mac.states_of({"AXValue": 1}, "check box")[0]
    assert "indeterminate" in mac.states_of({"AXValue": 2}, "check box")[0]
    assert "checked" not in mac.states_of({"AXValue": 1}, "label")[0]


def test_a_mac_node_reads_only_the_states_its_app_tells() -> None:
    assert mac.states_of({}, "push button")[1] == {"expanded", "invalid", "busy"}
    states, unread = mac.states_of({"AXExpanded": True, "AXInvalid": "false", "AXElementBusy": False}, "push button")
    assert "expanded" in states and "invalid" not in states and not unread


def test_a_dialog_that_asks_is_told_from_an_alert_on_windows_and_on_a_mac() -> None:
    assert [windows.role_of(uia(control=50032, aria_role=role)) for role in ("alert", "alertdialog")] == ["alert", "alert dialog"]
    assert [mac.role_of({"AXRole": "AXGroup", "AXSubrole": sub}, "panel") for sub in ("AXApplicationAlert", "AXApplicationAlertDialog")] == ["alert", "alert dialog"]
