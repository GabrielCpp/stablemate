"""The contrast of a text against its background, read from the picture of a page or of a desktop window."""

from __future__ import annotations

import os
import struct
import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.book.desktopsession import session_of
from ostler.book.device import Device
from ostler.book.desktopsession.linux import system_python
from ostler.servicebook import Legible, OnDark, OnLight, Part, Screen, Shows, pixels
from ostler.servicebook.browsing import Open
from ostler.servicebook.layout import InWindow, OnPage
from ostler.servicebook.seen import Seen
from ostler.servicebook.values import Mismatch
from ostler.servicebook.windows import Window, seen_of

PAGE = """<!doctype html><style>body{margin:0;background:#fff;font:32px sans-serif} h2{margin:0;padding:8px;font-weight:400}
.faint{color:#888} .night{background:#222;color:#eee} .far{margin-top:2000px}</style>
<main aria-label="Notes"><h2 class="faint">faint words</h2><h2 class="night">night words</h2><h2 class="far">far words</h2></main>"""

APP = """
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

sheet = Gtk.CssProvider()
sheet.load_from_data(b"window { background: #ffffff; } label { font-size: 32px; } #faint { color: #888888; } #strong { color: #000000; }")
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), sheet, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
window = Gtk.Window(title="Words")
window.set_default_size(500, 300)
window.move(137, 91)
column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=40)
window.add(column)
for name in ("faint", "strong"):
    label = Gtk.Label(label=name + " words")
    label.set_name(name)
    column.pack_start(label, False, False, 0)
window.connect("destroy", Gtk.main_quit)
window.show_all()
Gtk.main()
"""


class Board(Screen):
    """A board of words."""

    path = "/"
    faint = Part("heading", "faint words")
    night = Part("heading", "night words")
    far = Part("heading", "far words")


class Sheet(Screen):
    """A window of words."""

    path = "/"
    faint = Part("text", "faint words")
    strong = Part("text", "strong words")


def png(width: int, rows: Sequence[tuple[int, Sequence[tuple[int, ...]]]], kind: int = 2) -> bytes:
    """A PNG of the rows given, each written with its own filter."""
    step = 3 if kind == 2 else 4
    before = bytes(width * step)
    packed = b""
    for how, pixels_of_row in rows:
        line = bytes(value for pixel in pixels_of_row for value in pixel)
        written = bytearray()
        for at, value in enumerate(line):
            left = line[at - step] if at >= step else 0
            corner = before[at - step] if at >= step else 0
            up = before[at]
            guess = left + up - corner
            paeth = min((left, up, corner), key=lambda each: (abs(guess - each), (left, up, corner).index(each)))
            written.append((value - (0, left, up, (left + up) // 2, paeth)[how]) % 256)
        packed += bytes([how]) + bytes(written)
        before = line

    def chunk(name: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))

    head = struct.pack(">IIBBBBB", width, len(rows), 8, kind, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(packed)) + chunk(b"IEND", b"")


@pytest.mark.parametrize("kind", [2, 6])
def test_every_row_filter_of_a_png_is_read(kind: int) -> None:
    end = () if kind == 2 else (255,)
    white, gray = (255, 255, 255, *end), (136, 136, 136, *end)
    rows = [(how, [white, white, gray, gray, gray, white, white, white]) for how in range(5)]

    assert pixels.contrast(png(8, rows, kind)) == pytest.approx((3.54, "#888888", "#ffffff"), abs=0.01)


def test_a_colour_that_covers_two_pixels_is_not_taken_for_the_text() -> None:
    white, black = (255, 255, 255), (0, 0, 0)

    assert pixels.contrast(png(4, [(0, [white, black, black, white])])) == (1.0, "#ffffff", "#ffffff")


def test_a_text_drawn_one_screen_colour_at_a_time_is_read_at_its_full_colour() -> None:
    white, left, right = (255, 255, 255), (255, 160, 115), (115, 115, 192)

    read = pixels.contrast(png(4, [(0, [white, left, right, white])] * 4))

    assert read is not None and read[1:] == ("#737373", "#ffffff")
    assert read[0] > 4.5


def test_a_thin_text_spread_over_three_pixels_is_read_at_its_full_colour() -> None:
    white, left, middle, right = (255, 255, 255), (255, 200, 115), (160, 115, 160), (115, 200, 255)

    read = pixels.contrast(png(5, [(0, [white, left, middle, right, white])] * 4))

    assert read is not None and read[1:] == ("#737373", "#ffffff")


def test_strokes_that_each_miss_a_little_of_the_colour_give_it_together() -> None:
    white = (255, 255, 255)
    strokes = [(115, 130, 130), (130, 115, 130), (130, 130, 115)]

    read = pixels.contrast(png(3, [(0, [white, stroke, white]) for stroke in strokes]))

    assert read is not None and read[1:] == ("#737373", "#ffffff")


def test_a_box_with_nothing_drawn_has_no_contrast() -> None:
    assert pixels.contrast(png(2, [(0, [(255, 255, 255)] * 2)] * 2)) == (1.0, "#ffffff", "#ffffff")


def test_two_colours_in_one_box_are_not_read_as_a_darker_third() -> None:
    white, red, cyan = (255, 255, 255), (255, 120, 120), (120, 255, 255)

    read = pixels.contrast(png(5, [(0, [white, red, white, cyan, white])] * 4))

    assert read is not None and read[1] == "#ff7878"


def test_a_colour_met_on_one_row_is_not_taken_for_the_text() -> None:
    white, left, right = (255, 255, 255), (255, 160, 0), (0, 0, 192)

    assert pixels.contrast(png(4, [(0, [white, left, right, white])] + [(0, [white] * 4)] * 4)) == (1.0, "#ffffff", "#ffffff")


def test_only_the_box_of_a_part_is_read_at_the_scale_of_the_picture() -> None:
    white, black, gray = (255, 255, 255), (0, 0, 0), (136, 136, 136)
    rows = [(0, [white] * 6 + [black] * 2), (0, [white] * 3 + [gray] * 3 + [black] * 2)]

    read = pixels.contrast(png(8, rows), (0, 0, 3, 1), 2)

    assert read is not None and read[1] == "#888888"
    assert pixels.contrast(png(8, rows), (9, 0, 12, 1)) is None


def opened(browser: Any) -> Open:
    page = browser.new_page(viewport={"width": 640, "height": 480})
    page.set_content(PAGE)
    return Open(cast(Any, None), page)


def test_a_page_is_held_to_the_contrast_of_each_part(browser: Any) -> None:
    window = opened(browser)
    for held in (Legible(Board.night, Board.far), Legible(Board.faint, contrast=3)):
        OnPage().hold(window, Shows(*held.parts, layout=[held]), list(held.parts), [])

    due = [Board.night, Board.faint]
    with pytest.raises(Mismatch) as failed:
        OnPage().hold(window, Shows(*due, layout=[Legible(*due)]), due, [])

    assert failed.value.book == "shows faint at 4.5 to 1 or more"
    assert failed.value.service == "3.5 to 1, #888888 on #ffffff"


def test_a_page_is_held_to_the_ground_its_theme_gives(browser: Any) -> None:
    window = opened(browser)
    OnPage().hold(window, Shows(Board.night, Board.faint, layout=[OnDark(Board.night), OnLight(Board.faint)]), [Board.night, Board.faint], [])

    for held, told in ((OnDark(Board.faint), "shows faint on a dark ground"), (OnLight(Board.night), "shows night on a light ground")):
        with pytest.raises(Mismatch) as failed:
            OnPage().hold(window, Shows(*held.parts, layout=[held]), list(held.parts), [])

        assert failed.value.book == told
        assert failed.value.service.startswith("a ground of #")


def test_a_claim_reads_as_its_parts_and_its_ratio() -> None:
    assert str(Legible(Board.faint, Board.night, contrast=7)) == "shows faint, night at 7 to 1 or more"


@pytest.mark.parametrize("given", [{"contrast": 0.5}, {"contrast": 22}])
def test_a_ratio_no_two_colours_have_is_refused(given: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="between 1 and 21"):
        Legible(Board.faint, **given)


def test_a_claim_of_no_part_is_refused() -> None:
    with pytest.raises(ValueError, match="names no part"):
        Legible()


@dataclass
class Stood:
    page: Any


@pytest.fixture
def window(tmp_path: Path) -> Iterator[Window]:
    missing = session_of()(tmp_path, lambda name: (tmp_path / name).open("ab"), lambda holds, failed: holds()).missing()
    if missing:
        pytest.skip(", ".join(missing))
    script = tmp_path / "app.py"
    script.write_text(APP, encoding="utf-8")
    app = Window((system_python(), str(script)), timeout=30.0)
    app.start()
    try:
        app.launch()
        yield app
    finally:
        app.stop()


def test_a_desktop_window_is_read_where_its_tree_says_each_part_is(window: Window) -> None:
    parts = [Sheet.faint, Sheet.strong]
    window.until(lambda: {each.name for each in seen_of(window.nodes(), parts)} >= {"faint words", "strong words"}, "no words")
    seen: list[Seen] = seen_of(window.nodes(), parts)
    held = cast(Any, Stood(window))

    InWindow().hold(held, Shows(Sheet.strong, layout=[Legible(Sheet.strong, contrast=15)]), [Sheet.strong], seen)
    with pytest.raises(Mismatch) as failed:
        InWindow().hold(held, Shows(Sheet.faint, layout=[Legible(Sheet.faint)]), [Sheet.faint], seen)

    assert failed.value.service == "3.5 to 1, #888888 on #ffffff"


def test_a_phone_is_pictured_by_its_own_screencap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    adb = tmp_path / "adb"
    adb.write_text('#!/bin/sh\nprintf %s "$*"\n', encoding="utf-8")
    adb.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    assert Device.picture(cast(Any, SimpleNamespace(serial="seven"))) == (b"-s seven exec-out screencap -p", 1.0)
