"""The film of a desktop session: ffmpeg records the display the window draws on into one video per journey, and grabs
one frame of it when a step fails."""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path

from ostler.book.desktopsession.session import Session
from ostler.book.errors import BookError

EVEN = "crop=trunc(iw/2)*2:trunc(ih/2)*2"
PATIENCE = 60.0


class Filming:
    """With `video_dir` set, `begin` starts a video of the whole display and `finish` keeps it as `<video_dir>/<name>.mp4`.
    Without it, every verb does nothing."""

    video_dir: str | None = None
    session: Session | None
    filming: tuple[subprocess.Popen[bytes], str, float] | None = None

    def display(self) -> Session:
        if self.session is None:
            raise BookError("the desktop session is not started")
        return self.session

    def grab(self, *output: str) -> list[str]:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise BookError("a desktop play films its window with ffmpeg, and ffmpeg is not on PATH")
        return [ffmpeg, "-v", "error", "-y", *self.display().filmed(), *output]

    def begin(self, name: str) -> None:
        if self.video_dir is None:
            return
        kept = str(Path(self.video_dir) / f"{re.sub(r'[^A-Za-z0-9_.-]+', '-', name)}.mp4")
        film = subprocess.Popen(self.grab("-vf", EVEN, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", kept),
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.filming = (film, kept, time.monotonic())

    def offset(self) -> float | None:
        return None if self.filming is None else time.monotonic() - self.filming[2]

    def screenshot(self) -> str:
        """One frame of the display as it is now, kept beside the video under the moment it was taken, or "" with no video."""
        if self.filming is None:
            return ""
        _, kept, began = self.filming
        shot = f"{kept.removesuffix('.mp4')}-{time.monotonic() - began:06.1f}s.png"
        self.keep(self.display().still(shot) or self.grab("-frames:v", "1", shot))
        return shot

    def still(self, kept: Path) -> bytes:
        """The display as it is now, as a PNG with no pointer on it, film or none."""
        command = self.display().still(str(kept))
        if not command:
            command = self.grab("-frames:v", "1", str(kept))
            command[command.index("-i"):command.index("-i")] = self.display().pointerless
        self.keep(command)
        return kept.read_bytes()

    def keep(self, command: list[str]) -> None:
        try:
            done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False, timeout=PATIENCE)
        except subprocess.TimeoutExpired as slow:
            raise BookError(f"the system gave no frame of the display in {PATIENCE:.0f} s") from slow
        if done.returncode != 0:
            raise BookError(f"the display could not be grabbed: {done.stderr.strip()}")

    def finish(self) -> str:
        if self.filming is None:
            return ""
        (film, kept, _), self.filming = self.filming, None
        try:
            _, said = film.communicate(b"q", timeout=PATIENCE)
        except subprocess.TimeoutExpired as slow:
            film.kill()
            _, said = film.communicate()
            raise BookError(f"ffmpeg did not end the film in {PATIENCE:.0f} s: {said.decode().strip()}") from slow
        if film.returncode != 0:
            raise BookError(f"ffmpeg could not film the window: {said.decode().strip()}")
        return kept
