"""The recorded video as a file someone has to be able to open."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ostler.qa import android, drivers
from ostler.qa.drivers import DisplayRecorder


def _recorder(tmp_path: Path) -> DisplayRecorder:
    session = SimpleNamespace(qa_dir=tmp_path, offset_ms=lambda: 0, append=lambda record: None)
    return DisplayRecorder(
        session,  # ty: ignore[invalid-argument-type]  # pyright: ignore[reportArgumentType]
        "web",
        width=320,
        height=240,
        fps=5,
    )


def test_recording_uses_a_private_display_even_when_one_is_inherited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The headed browser must never land on the operator's desktop."""
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("ostler.qa.drivers.time.sleep", lambda seconds: None)
    spawned: list[list[str]] = []

    class _Proc:
        def __init__(self, argv: list[str], **kwargs: object) -> None:
            spawned.append(argv)
            self.stdin = None

        def poll(self) -> None:
            return None

    monkeypatch.setattr("ostler.qa.drivers.subprocess.Popen", _Proc)
    recorder = _recorder(tmp_path)
    env = recorder.start()
    assert spawned[0][0] == "Xvfb"
    assert env["DISPLAY"] == spawned[0][1] != ":0"
    assert recorder.argv()[recorder.argv().index("-i") + 1] == f"{env['DISPLAY']}.0"


def test_the_recorder_never_films_whatever_screen_display_happens_to_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The defect this pair of tests exists for: evidence that was somebody's desktop."""
    monkeypatch.setenv("DISPLAY", ":0")
    assert _recorder(tmp_path).display == ""

    session = SimpleNamespace(qa_dir=tmp_path, offset_ms=lambda: 0, append=lambda record: None)
    declared = DisplayRecorder(
        session,  # ty: ignore[invalid-argument-type]  # pyright: ignore[reportArgumentType]
        "web",
        width=320,
        height=240,
        fps=5,
        display=":99",
    )
    assert declared.display == ":99"
    assert ":99.0" in declared.argv()


def test_window_mode_is_refused_where_it_cannot_work_rather_than_filmed_wrong(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The mode grabs an X display, and macOS has none — so it says so instead of guessing."""
    monkeypatch.setattr(drivers.sys, "platform", "darwin")
    driver = SimpleNamespace(target={}, launcher=None)
    with pytest.raises(drivers.DriverBlocked, match="Linux-only"):
        drivers.PythonDriver._start_window_recorder(
            driver,  # ty: ignore[invalid-argument-type]  # pyright: ignore[reportArgumentType]
            {"required": True, "mode": "window"},
        )


def _drive_two_segments(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    pull_behavior: dict[str, bytes | None],
) -> tuple[android.ScreenRecording, list[list[str]]]:
    """Run `ScreenRecording.loop` through 2 screenrecord segments with canned `adb pull` results."""
    rec = android.ScreenRecording(tmp_path, "journey", "tok", clock=lambda: 1000, serial="emulator-5554")
    commands: list[list[str]] = []
    segment_count = 0

    class _FakeProc:
        def __init__(self, argv: list[str], **_kwargs: object) -> None:
            nonlocal segment_count
            segment_count += 1
            commands.append(argv)
            self._done = segment_count == 1
            if segment_count >= 2:
                rec.stop_event.set()

        def poll(self) -> int | None:
            return 0 if self._done else None

        def wait(self, timeout: float | None = None) -> int:
            self._done = True
            return 0

        def kill(self) -> None:
            self._done = True

    def fake_run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        commands.append(argv)
        if "pgrep" in argv:
            return subprocess.CompletedProcess(argv, 1, b"", b"")
        if "pull" in argv:
            remote, local = argv[-2], Path(argv[-1])
            payload = pull_behavior.get(remote)
            if payload is None:
                return subprocess.CompletedProcess(argv, 1, b"", b"remote object does not exist")
            local.write_bytes(payload)
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(android.subprocess, "Popen", _FakeProc)
    monkeypatch.setattr(android.subprocess, "run", fake_run)
    rec.loop()
    return rec, commands


@pytest.mark.parametrize("second_segment", [b"", None], ids=["zero-byte-stub", "missing-remote"])
def test_android_recording_keeps_valid_first_segment_when_trailing_segment_is_empty_or_unflushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second_segment: bytes | None
) -> None:
    rec, commands = _drive_two_segments(
        tmp_path,
        monkeypatch,
        {"/sdcard/ostler-tok-001.mp4": b"valid-mp4-data", "/sdcard/ostler-tok-002.mp4": second_segment},
    )

    assert rec.error == ""
    assert len(rec.segments) == 1
    assert rec.segments[0][0] == tmp_path / "journey-001.mp4"
    assert rec.segments[0][0].read_bytes() == b"valid-mp4-data"
    assert not (tmp_path / "journey-002.mp4").exists()
    rm_cmds = [cmd for cmd in commands if "rm" in cmd]
    assert len(rm_cmds) == 2
    assert all("-f" in cmd for cmd in rm_cmds)


def test_android_recording_errors_when_no_segment_can_be_pulled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec, _commands = _drive_two_segments(
        tmp_path,
        monkeypatch,
        {"/sdcard/ostler-tok-001.mp4": b"", "/sdcard/ostler-tok-002.mp4": None},
    )

    assert rec.segments == []
    assert rec.error == "could not pull Android recording segment"
    assert not (tmp_path / "journey-001.mp4").exists()
    assert not (tmp_path / "journey-002.mp4").exists()
