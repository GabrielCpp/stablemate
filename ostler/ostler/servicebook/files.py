"""Reads a file an act saved, and tells which of the book's words it has not."""

from __future__ import annotations

import subprocess
from pathlib import Path
from shutil import which

from ostler.servicebook.effects import File
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import within

PDF = b"%PDF-"
READS_SECONDS = 60


def lacks(said: File, path: Path) -> str | None:
    """The words a saved file has not, or None when it holds every one the book gives it."""
    text = _text(path) if said.holds else ""
    if text is None:
        return "is no text"
    missing = [f'"{each}"' for each in said.holds if not within(each, text)]
    return f"holds no {', '.join(missing)}" if missing else None


def _text(path: Path) -> str | None:
    data = path.read_bytes()
    if data.startswith(PDF):
        if which("pdftotext") is None:
            raise BookError("a saved PDF is read with the program pdftotext, which this machine has not: install poppler-utils")
        read = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=READS_SECONDS, check=False)
        return read.stdout.decode("utf-8", "replace") if read.returncode == 0 else None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None
