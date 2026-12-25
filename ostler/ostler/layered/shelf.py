"""Where the layered books of a repository stand, and how a command answers about one."""
from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

FORM = "from ostler.words import"


def is_layered(folder: Path) -> bool:
    front = folder / "service.py"
    return front.is_file() and FORM in front.read_text(encoding="utf-8")


def folder_of(root: Path, module: str) -> Path:
    return root.joinpath(*module.split("."))


def repository(module: str) -> str:
    return module.split(".")[1]


def listed(module: str, found: Iterable[str]) -> int:
    """Prints each finding of a book, then their count. The exit code says whether there are any."""
    found = list(found)
    for each in found:
        print(f"{module}: {each}")
    print(f"{module}: {len(found)} to fix" if found else f"{module}: clean")
    return 1 if found else 0


def refused(why: str) -> int:
    print(f"error: {why}", file=sys.stderr)
    return 2
