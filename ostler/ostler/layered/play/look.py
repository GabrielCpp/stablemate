"""Keeps the look of each case of a screen: one picture and its measures at each setting the book names."""
from __future__ import annotations

import re
from collections.abc import Iterable
from itertools import product
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered.front import SIZES
from ostler.layered.play.browser import Browser
from ostler.layered.play.drawn import Line

LONGEST = 180


class Camera:
    def __init__(self, folder: Path, window: Browser, looks: words.Looks) -> None:
        self.folder, self.window, self.looks = folder, window, looks
        self.met: set[Any] = set()
        self.made: set[Path] = set()
        self.told: list[str] = []

    def take(self, screen: Any, lines: list[Line], steps: list[str]) -> None:
        """Keeps the page as it stands now, unless the same parts of this screen are kept already."""
        case = screen, frozenset((line.role, id(line.part), line.off, line.on) for line in lines)
        if case in self.met:
            return
        self.met.add(case)
        named = self.free(self.folder / screen.__name__, name_of(steps))
        settings = product(self.looks.sizes, self.looks.themes)
        shots = self.window.looks([SIZES[size] for size in self.looks.sizes], self.looks.themes)
        for (size, theme), (picture, measures) in zip(settings, shots, strict=True):
            self.keep(named.with_name(f"{named.name}.{size}.{theme}.png"), picture)
            self.keep(named.with_name(f"{named.name}.{size}.{theme}.values"), "".join(f"{one}\n" for one in measures).encode())

    def files(self, homes: Iterable[str]) -> None:
        for address, content in self.window.files(homes):
            if content is None:
                self.told.append(f"not kept  {address}, which another address gives")
            else:
                self.keep(self.folder / "files" / re.sub(r"[?&]", "_", address.strip("/")), content)

    def left(self) -> list[Path]:
        """The files of the screens just taken that no case makes any more."""
        screens = {file.parent for file in self.made if file.parent.parent == self.folder and file.parent.name != "files"}
        return sorted(file for screen in screens for file in screen.iterdir() if file not in self.made)

    def free(self, screen: Path, name: str) -> Path:
        taken = {file.name.split(".")[0] for file in self.made if file.parent == screen}
        nth = next(n for n in range(1, len(taken) + 2) if (name if n == 1 else f"{name}-{n}") not in taken)
        return screen / (name if nth == 1 else f"{name}-{nth}")

    def keep(self, file: Path, content: bytes) -> None:
        self.made.add(file)
        before = file.read_bytes() if file.is_file() else None
        if before == content:
            return
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
        self.told.append(f"{'new' if before is None else 'changed'}  {file.relative_to(self.folder.parent)}")


def name_of(steps: list[str]) -> str:
    """The name of a case: what was done after the page opened."""
    first, *then = steps
    said = [first.partition(", when ")[2], *then]
    return "-".join(filter(None, (re.sub(r"[^a-z0-9]+", "-", one.lower()).strip("-") for one in said)))[:LONGEST] or "open"
