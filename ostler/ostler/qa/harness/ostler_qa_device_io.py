"""Device I/O helpers for the QA hierarchy harness: adb/simctl screenshots, swipes and uiautomator dumps."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

PHONE_ENV = "STABLEMATE_PHONE"
PLATFORM_ENV = "STABLEMATE_PHONE_PLATFORM"
SWIPE_TIMEOUT_S = 15.0
SWIPE_HOLD_S = 0.3


def phone_platform() -> str:
    """The platform the stack's bring-up chose (`android` or `ios`), or empty when unset."""
    return os.environ.get(PLATFORM_ENV, "").strip().lower()


def _run(command: list[str], *, timeout: float) -> str:
    done = subprocess.run(  # noqa: S603 - fixed argv, built from the constants above
        command, capture_output=True, text=True, timeout=timeout, check=False
    )
    if done.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command)} exited {done.returncode}: {(done.stderr or done.stdout).strip()}"
        )
    return done.stdout


def _adb_serial(timeout: float) -> str:
    """The phone `maestro test` drives: the one the stack's bring-up chose, else the one `adb get-serialno` names."""
    phone = os.environ.get(PHONE_ENV, "")
    if phone:
        return phone
    if phone_platform() == "ios":
        raise RuntimeError(f"{PHONE_ENV} must be set to an iOS device UDID when {PLATFORM_ENV} is ios")
    if shutil.which("adb") is None:
        raise RuntimeError("the adb CLI is not installed on this machine")
    return _run(["adb", "get-serialno"], timeout=timeout).strip()


def adb_swipe(x: int, y0: int, y1: int) -> None:
    """Drag from (x, y0) to (x, y1) and hold still before lifting, so the list does not fling past the drag.

    Android-only via `adb shell input motionevent`; on iOS returns cleanly without invoking `adb`."""
    if phone_platform() == "ios":
        return
    moves = [f"input motionevent MOVE {x} {y0 + (y1 - y0) * step // 4}" for step in range(1, 5)]
    command = "; ".join(
        [f"input motionevent DOWN {x} {y0}", *moves, f"sleep {SWIPE_HOLD_S:g}", f"input motionevent UP {x} {y1}"]
    )
    serial = os.environ.get(PHONE_ENV, "")
    adb = ["adb"] + (["-s", serial] if serial else [])
    _run([*adb, "shell", command], timeout=SWIPE_TIMEOUT_S)


def uiautomator_dump(*, udid: str = "", timeout: float = 120.0) -> str:
    """The screen's raw XML from `uiautomator dump` — Android, where Maestro does not reach."""
    if shutil.which("adb") is None:
        raise RuntimeError("the adb CLI is not installed on this machine")
    target = udid or os.environ.get(PHONE_ENV, "")
    adb = ["adb"] + (["-s", target] if target else [])
    remote = "/sdcard/ostler-vet-hierarchy.xml"
    _run([*adb, "shell", "uiautomator", "dump", remote], timeout=timeout)
    return _run([*adb, "exec-out", "cat", remote], timeout=timeout)


def screenshot(path: Path, *, udid: str = "", timeout: float = 120.0) -> Path:
    """Photograph the device screen, routing iOS simulators to `xcrun simctl` and Android devices to `adb`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    target = udid or os.environ.get(PHONE_ENV, "")
    platform = phone_platform()
    if platform == "ios":
        if shutil.which("xcrun") is None:
            raise RuntimeError("xcrun is not installed on this machine to capture an iOS simulator screenshot")
        _run(["xcrun", "simctl", "io", target or "booted", "screenshot", str(path)], timeout=timeout)
        return path
    if shutil.which("adb") is not None:
        command = ["adb"] + (["-s", target] if target else []) + ["exec-out", "screencap", "-p"]
        done = subprocess.run(  # noqa: S603 - fixed argv
            command, capture_output=True, timeout=timeout, check=False
        )
        if done.returncode == 0 and done.stdout:
            path.write_bytes(done.stdout)
            return path
    if platform != "android" and shutil.which("xcrun") is not None:
        _run(["xcrun", "simctl", "io", target or "booted", "screenshot", str(path)], timeout=timeout)
        return path
    raise RuntimeError(
        "no device screenshot tool is installed: adb (Android) or xcrun simctl (iOS simulator)"
    )
