"""iOS simulator parity and extracted device I/O for the QA hierarchy harness."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ostler.qa.harness_host import load_harness_module

device_io = load_harness_module("ostler_qa_device_io")
hierarchy = load_harness_module("ostler_qa_hierarchy")


def test_hierarchy_reexports_device_io_helpers() -> None:
    assert hierarchy.screenshot is device_io.screenshot
    assert hierarchy.adb_swipe is device_io.adb_swipe
    assert hierarchy._adb_serial is device_io._adb_serial
    assert hierarchy._run is device_io._run


def test_ios_screenshot_uses_xcrun_simctl_without_calling_adb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.setenv("STABLEMATE_PHONE", "SIM-UDID-1234")
    monkeypatch.setattr(device_io.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(device_io.subprocess, "run", fake_run)

    out = tmp_path / "shots" / "screen.png"
    result = hierarchy.screenshot(out)

    assert result == out
    assert out.parent.is_dir()
    assert commands == [["xcrun", "simctl", "io", "SIM-UDID-1234", "screenshot", str(out)]]


def test_ios_screenshot_defaults_to_booted_when_no_udid_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.delenv("STABLEMATE_PHONE", raising=False)
    monkeypatch.setattr(device_io.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(device_io.subprocess, "run", fake_run)

    out = tmp_path / "screen.png"
    hierarchy.screenshot(out)

    assert commands == [["xcrun", "simctl", "io", "booted", "screenshot", str(out)]]


def test_ios_screenshot_errors_cleanly_when_xcrun_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.setattr(device_io.shutil, "which", lambda tool: "/usr/bin/adb" if tool == "adb" else None)

    with pytest.raises(RuntimeError, match="xcrun is not installed"):
        hierarchy.screenshot(tmp_path / "screen.png")


def test_android_screenshot_uses_adb_screencap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, b"\x89PNG\r\n", b"")

    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "android")
    monkeypatch.setenv("STABLEMATE_PHONE", "emulator-5554")
    monkeypatch.setattr(device_io.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(device_io.subprocess, "run", fake_run)

    out = tmp_path / "screen.png"
    hierarchy.screenshot(out)

    assert commands == [["adb", "-s", "emulator-5554", "exec-out", "screencap", "-p"]]
    assert out.read_bytes() == b"\x89PNG\r\n"


def test_ios_adb_swipe_does_not_invoke_adb(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.setattr(
        device_io.subprocess, "run", lambda *args, **kwargs: pytest.fail("adb must not run on iOS")
    )

    hierarchy.adb_swipe(540, 1200, 400)


def test_android_adb_swipe_runs_motionevent_sequence(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "android")
    monkeypatch.setenv("STABLEMATE_PHONE", "emulator-5554")
    monkeypatch.setattr(device_io.subprocess, "run", fake_run)

    hierarchy.adb_swipe(540, 1200, 400)

    assert len(commands) == 1
    assert commands[0][:4] == ["adb", "-s", "emulator-5554", "shell"]
    assert "input motionevent DOWN 540 1200" in commands[0][4]
    assert "input motionevent UP 540 400" in commands[0][4]


def test_device_screen_skips_adb_scroll_scan_on_ios(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.setattr(
        device_io.subprocess, "run", lambda *args, **kwargs: pytest.fail("adb must not run on iOS")
    )
    reads = 0

    def reader(timeout: float) -> str:
        nonlocal reads
        reads += 1
        return json.dumps({
            "attributes": {},
            "children": [
                {
                    "attributes": {
                        "bounds": "[0,100][1080,1500]",
                        "class": "XCUIElementTypeScrollView",
                        "scrollable": "true",
                    },
                    "children": [],
                },
                {
                    "attributes": {
                        "bounds": "[40,200][1040,300]",
                        "class": "XCUIElementTypeStaticText",
                        "text": "Visible",
                    },
                    "children": [],
                },
            ],
        })

    screen = hierarchy.DeviceScreen(reader=reader)
    reading = screen.read(10.0)
    assert reading is not None
    assert reading.shown({"role": "text", "name": "Visible"})
    assert not reading.shown({"role": "button", "name": "Below Fold"})
    assert reads == 1


def test_ios_adb_serial_uses_env_and_never_calls_adb(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STABLEMATE_PHONE_PLATFORM", "ios")
    monkeypatch.setenv("STABLEMATE_PHONE", "SIM-UDID-9999")
    monkeypatch.setattr(
        device_io.subprocess, "run", lambda *args, **kwargs: pytest.fail("adb must not run on iOS")
    )

    assert hierarchy._adb_serial(5.0) == "SIM-UDID-9999"

    monkeypatch.delenv("STABLEMATE_PHONE", raising=False)
    with pytest.raises(RuntimeError, match="STABLEMATE_PHONE must be set"):
        hierarchy._adb_serial(5.0)
