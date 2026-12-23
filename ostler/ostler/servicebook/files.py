"""Reads a file an act saved, and tells which of the book's words it has not."""

from __future__ import annotations

import subprocess
from io import BytesIO
from pathlib import Path
from shutil import which
from xml.etree import ElementTree
from zipfile import ZipFile, is_zipfile

from ostler.servicebook.effects import File
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import within

PDF = b"%PDF-"
WORKBOOK = "xl/workbook.xml"
SHARED = "xl/sharedStrings.xml"
CELLS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
READS_SECONDS = 60


def lacks(said: File, path: Path) -> str | None:
    """The words a saved file has not, or None when it holds every one the book gives it."""
    text = told(path) if said.holds else ""
    if text is None:
        return "is no text"
    missing = [f'"{each}"' for each in said.holds if not within(each, text)]
    return f"holds no {', '.join(missing)}" if missing else None


def told(path: Path) -> str | None:
    """The text a person reads in a saved file, or None when it holds none."""
    data = path.read_bytes()
    if data.startswith(PDF):
        if which("pdftotext") is None:
            raise BookError("a saved PDF is read with the program pdftotext, which this machine has not: install poppler-utils")
        read = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=READS_SECONDS, check=False)
        return read.stdout.decode("utf-8", "replace") if read.returncode == 0 else None
    if is_zipfile(BytesIO(data)):
        return _workbook(data)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _workbook(data: bytes) -> str | None:
    """Every sheet of a workbook, one line a row and a tab between two cells."""
    with ZipFile(BytesIO(data)) as packed:
        names = packed.namelist()
        if WORKBOOK not in names:
            return None
        shared = [_words(each) for each in ElementTree.fromstring(packed.read(SHARED))] if SHARED in names else []
        sheets = sorted((each for each in names if each.startswith("xl/worksheets/sheet")), key=lambda each: (len(each), each))
        rows = [row for each in sheets for row in ElementTree.fromstring(packed.read(each)).iter(f"{CELLS}row")]
    return "\n".join("\t".join(_cell(each, shared) for each in row.iter(f"{CELLS}c")) for row in rows)


def _cell(cell: ElementTree.Element, shared: list[str]) -> str:
    if cell.get("t") == "inlineStr":
        return _words(cell)
    value = cell.findtext(f"{CELLS}v", "")
    return shared[int(value)] if cell.get("t") == "s" and value else value


def _words(within: ElementTree.Element) -> str:
    return "".join(each.text or "" for each in within.iter(f"{CELLS}t"))
