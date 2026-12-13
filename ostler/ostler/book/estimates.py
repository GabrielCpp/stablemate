"""Which journeys are new on this branch and state no estimate of their time."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core.trunk import trunk
from ostler.book.service import Service
from ostler.book.sources import git

NO_MATCH = 1


def unestimated(service: Service[Any]) -> list[str]:
    """The journeys that state no `estimate_s` and were not in their folder where this branch left its trunk. A folder
    that was not there either is a book that moved or a new one: a journey declared elsewhere in the repository then
    moved. Nothing is new where git or a trunk is missing."""
    silent: dict[Path, list[str]] = {}
    for journey in service.journeys:
        if not journey.estimate_s:
            folder = Path(sys.modules[journey.__module__].__file__ or "").parent
            silent.setdefault(folder, []).append(journey.__name__)
    found: list[str] = []
    for folder, names in silent.items():
        left = left_trunk_at(folder)
        if left:
            known = classes_at(folder, left, ".") or classes_at(folder, left, ":/*.py")
            found += [name for name in names if name not in known]
    return found


def left_trunk_at(folder: Path) -> str:
    base = trunk(folder)
    if base is None:
        return ""
    try:
        return git(str(folder), "merge-base", "HEAD", base.ref).strip()
    except subprocess.CalledProcessError:
        return ""


def classes_at(folder: Path, commit: str, where: str) -> frozenset[str]:
    try:
        lines = git(str(folder), "grep", "-hoE", r"^class \w+", commit, "--", where)
    except subprocess.CalledProcessError as failed:
        if failed.returncode == NO_MATCH:
            return frozenset()
        raise
    return frozenset(line.removeprefix("class ") for line in lines.splitlines())
