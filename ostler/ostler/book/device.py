"""An Android device for the surfaces that are mobile screens. Reads the screen the way the QA harness does, through
the one resident Maestro, and acts on it through adb, so a book never imports either.

Every wait is on a condition: a component present, absent or enabled in a fresh reading of the screen. No wait is
on a clock."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from ostler.book.errors import BookError, Unhealthy
from ostler.book.nodedriver import NodeDriver
from ostler.book.nodes import Node, nodes_of
from ostler.book.listjudge import ListJudge
from ostler.book import placement
from ostler.book.pointing import holds, place_beside
from ostler.book.proxy import Recording
from ostler.book.screen import ROLES, Component
from ostler.qa import android, phones
from ostler.qa.android import ScreenRecording
from ostler.qa.harness_host import load_harness_module


CHUNK = 12
CHUNK_PAUSE_S = 0.08
TAPPED = frozenset({"Button", "ImageButton", "EditText", "CheckBox", "Switch", "RadioButton"})
SWIPES = 50
READER_START = 120.0
PICTURED_SECONDS = 60.0


class Device(NodeDriver):
    """Same verbs as `Browser`, aimed at an app on an Android device. `app_id` is the bundle id the app installs as;
    `serial` picks the device when several are attached."""

    watcher = "a phone"

    def __init__(self, app_id: str, lang: str = "", serial: str = "", timeout: float = 20.0):
        self.app_id = app_id
        self.lang = lang
        self.serial = serial or phones.android_serial()
        self.timeout = timeout
        self.video_dir: str | None = None
        self._recording: ScreenRecording | None = None
        self._name = ""
        self._began = 0.0
        self._screen = load_harness_module("ostler_qa_hierarchy")
        self.lists = ListJudge()
        self.recording: Recording | None = None
        self.marked = 0

    def start(self) -> None:
        for tool in ("adb", "maestro"):
            if shutil.which(tool) is None:
                raise Unhealthy(f"a mobile book drives a device through {tool}, which is not on PATH")
        if self.serial:
            os.environ["ANDROID_SERIAL"] = self.serial
        if not android.ready(self.serial):
            raise Unhealthy("a mobile book needs an Android device or emulator that adb reports as attached")
        self._read(READER_START)

    def stop(self) -> None:
        self._screen.release_device()

    def adb(self, *args: str, timeout: float = 120) -> str:
        done = subprocess.run([*android.adb(self.serial), *args], capture_output=True, text=True, timeout=timeout, check=False)
        if done.returncode:
            raise BookError(f"adb {' '.join(args[:3])} exited {done.returncode}: {(done.stderr or done.stdout).strip()}")
        return done.stdout

    def picture(self) -> tuple[bytes, float]:
        """The screen as a PNG, whose pixels are the units of a box."""
        done = subprocess.run([*android.adb(self.serial), "exec-out", "screencap", "-p"], capture_output=True, timeout=PICTURED_SECONDS, check=False)
        if done.returncode:
            raise BookError(f"adb screencap exited {done.returncode}: {done.stderr.decode(errors='replace').strip()}")
        return done.stdout, 1.0

    def launch(self) -> None:
        self.lists.forget_picks()
        self.adb("shell", "monkey", "--pct-syskeys", "0", "-p", self.app_id, "-c", "android.intent.category.LAUNCHER", "1")

    def leave(self) -> None:
        self.adb("shell", "input", "keyevent", "3")

    def restart(self) -> None:
        self.adb("shell", "am", "force-stop", self.app_id)
        self.launch()

    def clear(self) -> None:
        self.lists.forget_picks()
        self.adb("shell", "pm", "clear", self.app_id)

    def forward(self, port: int) -> None:
        self.adb("forward", f"tcp:{port}", f"tcp:{port}")

    def begin(self, name: str) -> None:
        """Starts a recording named `name`, when a video directory is set."""
        if self.video_dir is None:
            return
        self._name = name
        self._recording = ScreenRecording(Path(self.video_dir), re.sub(r"[^A-Za-z0-9_.-]+", "-", name), str(os.getpid()),
                                          lambda: int((time.monotonic() - self._began) * 1000), self.serial)
        self._began = time.monotonic()
        self._recording.start()
        if self._recording.error:
            raise BookError(f"the screen recording failed to start: {self._recording.error}")

    def offset(self) -> float | None:
        """Seconds from the start of the recording to now, or None when nothing is recording."""
        return time.monotonic() - self._began if self._recording is not None else None

    def finish(self) -> str:
        """Ends the recording. The video is kept as `<video_dir>/<name>.mp4` and its path returned."""
        recording, self._recording = self._recording, None
        if recording is None:
            return ""
        recording.stop_event.set()
        assert recording.thread is not None
        recording.thread.join(timeout=45 * (len(recording.remote_segments) + 2))
        if recording.error:
            raise BookError(f"the screen recording failed: {recording.error}")
        paths = [path for path, _start, _end in recording.segments]
        kept = ""
        if paths:
            kept = str(Path(self.video_dir or ".") / (re.sub(r"[^A-Za-z0-9_.-]+", "-", self._name) + ".mp4"))
            joined(paths, kept)
        for path in paths:
            path.unlink(missing_ok=True)
        return kept

    def nodes(self) -> list[Node]:
        return nodes_of(self._read(self.timeout))

    def _read(self, within: float) -> str:
        """One reading of the screen. The first one of a play also puts the reader on the phone, so `start` takes it and
        gives it longer: on a phone that has just booted that takes more than a read may."""
        for _attempt in range(2):
            try:
                return self._screen.resident_reader(within)
            except RuntimeError as unread:
                if "Failed to inspect UI" not in str(unread):
                    raise
        return self._screen.resident_reader(within)

    def plays(self, node: Node, component: Component) -> bool:
        role = ROLES.get(component.kind)
        if role == "textbox":
            return node.kind == "EditText"
        if role == "button":
            return node.kind in ("Button", "ImageButton", "View", "TextView")
        return True

    def match(self, screen: list[Node], component: Component) -> Node | None:
        if component.id is not None:
            return super().match(screen, component)
        assert component.label is not None
        name, role = component.label[self.lang], ROLES.get(component.kind)
        if role == "button":
            return self._match_button(screen, name)
        if role == "textbox":
            return self._match_textbox(screen, name)
        return super().match(screen, component)

    def _match_button(self, screen: list[Node], name: str) -> Node | None:
        hits = [n for n in screen if self.called(n, name)]
        native = next((n for n in hits if n.kind in ("Button", "ImageButton", "View")), None)
        if native is not None:
            return native
        text_hits = [n for n in hits if n.kind == "TextView"]
        wrapped = next(
            (n for n in text_hits if any(o.kind in ("Button", "ImageButton") and n.inside(o) for o in screen)),
            None,
        )
        return wrapped or (text_hits[0] if text_hits else None)

    def _match_textbox(self, screen: list[Node], name: str) -> Node | None:
        direct = next((n for n in screen if self.called(n, name) and n.kind == "EditText"), None)
        if direct is not None:
            return direct
        edits = [n for n in screen if n.kind == "EditText"]
        labels = [n for n in screen if n.kind == "TextView" and self.called(n, name)]
        inside = [e for e in edits if any(lbl.inside(e) for lbl in labels)]
        if inside:
            return min(inside, key=lambda e: e.area)
        overlap = [
            e for e in edits
            if any(
                lbl.box[0] >= e.box[0] and lbl.box[2] <= e.box[2] and lbl.box[3] >= e.box[1] and lbl.box[1] < e.box[3]
                for lbl in labels
            )
        ]
        return min(overlap, key=lambda e: e.area) if overlap else None

    def tap(self, node: Node) -> None:
        x, y = self.on_screen(node)
        self.adb("shell", "input", "tap", str(x), str(y))

    def press_beside(self, component: Component) -> None:
        """Taps beside a control, where nothing drawn takes the tap when the screen has such a place."""
        node, screen = self.locate(component), self.nodes()
        place = place_beside(node.box, placement.display(screen), lambda at: any(holds(each.box, at) and each.kind in TAPPED for each in screen))
        if place is None:
            raise BookError(f"{component.found_by(self.lang)} leaves no place beside it on the screen to tap")
        self.adb("shell", "input", "tap", str(place[0]), str(place[1]))

    def swipe(self, node: Node, screen: list[Node]) -> None:
        start, end = placement.swipe_path(node, screen)
        self.adb("shell", "input", "swipe", str(start[0]), str(start[1]), str(end[0]), str(end[1]), "300")

    def on_screen(self, node: Node) -> tuple[int, int]:
        """Swipes the screen until the centre of `node` lies inside it, stopping where the screen stops changing, and
        returns that centre. The topmost drawn node there must be `node` or inside it, else the step fails naming what
        covers it."""
        screen = self.nodes()
        for _swipe in range(SWIPES):
            now = placement.current(node, screen)
            if now is None:
                raise BookError(f"{placement.described(node)} is not on screen: it is gone from the screen")
            left, top, right, bottom = placement.display(screen)
            x, y = now.centre
            if left <= x < right and top <= y < bottom:
                return placement.uncovered(now, screen)
            self.swipe(now, screen)
            after = self.nodes()
            if after == screen:
                break
            screen = after
        raise BookError(f"{placement.described(node)} is not on screen: off screen, and the screen stops moving")

    def type_into(self, component: Component, value: str, within: Component | None = None) -> None:
        self.tap(self.locate(component, within))
        self.adb("shell", "input", "keycombination", "113", "29")
        self.adb("shell", "input", "keyevent", "67")
        pause = min(self.timeout, CHUNK_PAUSE_S)
        for start in range(0, len(value), CHUNK):
            self.adb("shell", "input", "text", shlex.quote(value[start:start + CHUNK].replace(" ", "%s")))
            if pause > 0:
                time.sleep(pause)
        self.dismiss_keyboard()

    def dismiss_keyboard(self) -> None:
        if "mInputShown=true" not in self.adb("shell", "dumpsys", "input_method"):
            return
        self.adb("shell", "input", "keyevent", "4")
        deadline = time.monotonic() + min(self.timeout, 2.0)
        while time.monotonic() < deadline and "mInputShown=true" in self.adb("shell", "dumpsys", "input_method"):
            time.sleep(0.05)

    def back(self) -> None:
        self.adb("shell", "input", "keyevent", "4")


def _pick_largest(paths: list[Path]) -> Path:
    non_empty = [path for path in paths if path.is_file() and path.stat().st_size > 0]
    return max(non_empty, key=lambda path: path.stat().st_size) if non_empty else paths[-1]


def joined(paths: list[Path], target: str) -> None:
    """One video out of the segments the device wrote, in order."""
    if len(paths) == 1:
        os.replace(paths[0], target)
        return
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        os.replace(_pick_largest(paths), target)
        return
    listing = Path(target + ".list")
    listing.write_text("".join(f"file {shlex.quote(str(path))}\n" for path in paths), encoding="utf-8")
    try:
        done = subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", target],
                              capture_output=True, text=True, timeout=120, check=False)
    except FileNotFoundError:
        os.replace(_pick_largest(paths), target)
        return
    finally:
        listing.unlink(missing_ok=True)
    if done.returncode:
        raise BookError(f"ffmpeg could not join the recording segments: {done.stderr.strip()}")
