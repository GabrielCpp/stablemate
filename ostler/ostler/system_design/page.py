"""Read the `Shape` section of a system design page: its claims, the skill sections they cite and the roles they fill."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_CLAIM = re.compile(r"^- \*\*(?P<family>[^*]+)\*\*:\s*(?P<text>.+)$")
_FILL = re.compile(r"^\s+- (?P<role>[^:\[\]]+):\s*(?P<values>.+)$")
_CITED = re.compile(r'`(?P<skill>[a-z][a-z0-9-]*)`(?P<sections>(?:\s+(?:and\s+)?"[^"]+")+)')
_LINK = re.compile(r"\[(?P<label>[^\]]+)\]\((?P<target>[^)\s#]+)[^)]*\)")


@dataclass(frozen=True)
class Citation:
    skill: str
    section: str


@dataclass(frozen=True)
class Fill:
    role: str
    names: tuple[str, ...]
    pages: tuple[Path, ...]


@dataclass(frozen=True)
class Claim:
    family: str
    text: str
    citations: tuple[Citation, ...]
    pages: tuple[Path, ...]
    fills: tuple[Fill, ...]


@dataclass(frozen=True)
class Page:
    path: Path
    title: str
    claims: tuple[Claim, ...]

    def is_named_by(self, fill: Fill) -> bool:
        return self.path in fill.pages or self.title.casefold() in (name.casefold() for name in fill.names)


def _linked(text: str, folder: Path) -> tuple[Path, ...]:
    return tuple((folder / found["target"]).resolve() for found in _LINK.finditer(text))


def _citations(text: str) -> tuple[Citation, ...]:
    return tuple(
        Citation(found["skill"], section)
        for found in _CITED.finditer(text)
        for section in re.findall(r'"([^"]+)"', found["sections"])
    )


def _fill(role: str, values: str, folder: Path) -> Fill:
    names = tuple(part.strip() for part in _LINK.sub(lambda found: found["label"], values).split(",") if part.strip())
    return Fill(role.strip(), names, _linked(values, folder))


def _shape_lines(text: str) -> list[str]:
    lines: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Shape"
        elif inside:
            lines.append(line)
    return lines


def _title(text: str, path: Path) -> str:
    return next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), path.stem)


def read(path: Path) -> Page:
    """The page at *path* with every claim of its `Shape` section, in page order."""
    text = path.read_text(encoding="utf-8")
    folder = path.parent
    claims: list[Claim] = []
    for line in _shape_lines(text):
        claim = _CLAIM.match(line)
        fill = _FILL.match(line)
        if claim:
            body = claim["text"].strip()
            claims.append(Claim(claim["family"].strip(), body, _citations(body), _linked(body, folder), ()))
        elif fill and claims:
            last = claims[-1]
            claims[-1] = Claim(
                last.family, last.text, last.citations, last.pages,
                (*last.fills, _fill(fill["role"], fill["values"], folder)),
            )
    return Page(path.resolve(), _title(text, path), tuple(claims))
