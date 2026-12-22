"""A photo picked on a phone as a person picks it: it is among the phone's photos, and the system's picker shows the newest first."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ostler.book.device import Device
from ostler.book.labels import as_label
from ostler.book.screen import Component
from ostler.servicebook.gestures import Upload
from ostler.servicebook.loading import BookError

ALBUM = "/sdcard/Pictures/ostler"
NEWEST = Component(None, "static", as_label("Photo taken on {when}"))
SCAN = ("content", "call", "--uri", "content://media", "--method", "scan_volume", "--arg", "external_primary")


def pick_photo(phone: Device, opens: Component, within: Component | None, sent: Upload) -> None:
    """Puts the photo on the phone, taps what opens the picker, and taps the photo. The newest is in view once the picker is
    open, so nothing is scrolled to find it: a swipe down puts an opening picker away."""
    held = sent.in_browser
    if not str(held["mimeType"]).startswith("image/"):
        raise BookError(f"{sent.name} is no image, and a phone's picker shows photos")
    with tempfile.TemporaryDirectory() as folder:
        photo = Path(folder) / Path(sent.name).name
        photo.write_bytes(held["buffer"])
        phone.adb("shell", "mkdir", "-p", ALBUM)
        phone.adb("push", str(photo), f"{ALBUM}/{photo.name}")
    phone.adb("shell", *SCAN)
    phone.press(opens, within)
    if (newest := phone.await_node(NEWEST, True)) is not None:
        phone.tap(newest)


def forget_photos(phone: Device) -> None:
    """Takes the play's own photos off the phone, so the next one is the newest and a person's own stay."""
    if phone.adb("shell", f"ls -d {ALBUM} 2>/dev/null || true").strip():
        phone.adb("shell", "rm", "-rf", ALBUM)
        phone.adb("shell", *SCAN)
