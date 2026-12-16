"""The film of a desktop window, recorded from a display of its own."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from book_fakes import Plain
from ostler.book import desktopvideo
from ostler.book.desktopsession.linux import SIZE, LinuxSession
from ostler.book.desktopvideo import Filming
from ostler.book.errors import BookError
from ostler.book.runner import attempt
from test_book_landing import DAY, Go, Tap, Where

filmable = pytest.mark.skipif(shutil.which("Xvfb") is None or shutil.which("ffmpeg") is None, reason="needs Xvfb and ffmpeg")


@pytest.fixture
def display() -> Iterator[str]:
    read, write = os.pipe()
    xvfb = subprocess.Popen(["Xvfb", "-displayfd", str(write), "-screen", "0", f"{SIZE}x24", "-nolisten", "tcp"], pass_fds=(write,),
                            stderr=subprocess.DEVNULL)
    os.close(write)
    with os.fdopen(read) as said:
        number = said.readline().strip()
    yield f":{number}"
    xvfb.terminate()
    xvfb.wait()


class Window(Filming):
    def __init__(self, display: str, video_dir: str | None) -> None:
        self.session = LinuxSession(Path(), log=lambda name: open(os.devnull, "ab"), until=lambda holds, failed: holds())
        self.session.env = {"DISPLAY": display}
        self.video_dir = video_dir


@filmable
def test_a_journey_is_filmed_into_one_video_and_a_failing_moment_into_one_frame(display: str, tmp_path: Path) -> None:
    window = Window(display, str(tmp_path))

    window.begin("Filter by status")
    shot = window.screenshot()
    kept = window.finish()

    assert kept == str(tmp_path / "Filter-by-status.mp4") and Path(kept).stat().st_size > 0
    assert shot.startswith(str(tmp_path / "Filter-by-status-")) and shot.endswith(".png") and Path(shot).stat().st_size > 0
    assert window.offset() is None


@filmable
def test_a_window_with_no_video_folder_films_nothing(display: str) -> None:
    window = Window(display, None)

    window.begin("Filter by status")

    assert (window.offset(), window.screenshot(), window.finish()) == (None, "", "")


def test_a_display_that_gives_no_film_ends_the_play_and_not_waits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stuck = tmp_path / "ffmpeg"
    stuck.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
    stuck.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(desktopvideo, "PATIENCE", 0.3)
    window = Window(":0", str(tmp_path))
    window.begin("Filter by status")

    with pytest.raises(BookError, match="no frame"):
        window.screenshot()
    with pytest.raises(BookError, match="did not end the film"):
        window.finish()


class Filmed(Where):
    def __init__(self, on: bool, arrived: bool) -> None:
        super().__init__(on=on, arrived=arrived)
        self.shots = 0

    def screenshot(self) -> str:
        self.shots += 1
        return f"videos/Journey-{self.shots}.png"


def test_a_failing_step_keeps_a_screenshot_and_a_passing_step_takes_none():
    surface = Filmed(on=False, arrived=False)
    failed = attempt(Go(), Plain(DAY), surface)
    passed = attempt(Tap(), Plain(DAY), surface)
    assert (failed.ok, failed.shot) == (False, "videos/Journey-1.png")
    assert (passed.ok, passed.shot, surface.shots) == (True, "", 1)
