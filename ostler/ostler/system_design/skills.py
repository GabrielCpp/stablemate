"""Find an installed skill by the name a design page cites, the section it cites and the script that places code."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_HEADING = re.compile(r"^#{1,6}\s+(?P<text>.+?)\s*$")
PLACEMENT_SCRIPT = "scripts/design_placement.py"
VERIFIER_SCRIPT = "scripts/design_verify.py"
SKILL_FOLDERS = (".claude/skills", ".agents/skills")


@dataclass(frozen=True)
class Section:
    heading: str
    file: Path
    line: int


def roots(repo: Path | None, home: Path) -> list[Path]:
    """The skill folders of the repository first, then of the home directory."""
    owners = [owner for owner in (repo, home) if owner is not None]
    return [owner / folder for owner in owners for folder in SKILL_FOLDERS]


def find(name: str, skill_roots: list[Path]) -> Path | None:
    """The folder of the skill cited as *name*: the first root that holds it wins, an exact folder name before a prefixed one."""
    for root in skill_roots:
        folders = sorted(found.parent for found in root.rglob("SKILL.md")) if root.is_dir() else []
        exact = [folder for folder in folders if folder.name == name]
        prefixed = [folder for folder in folders if folder.name.endswith(f"-{name}")]
        if exact or prefixed:
            return (exact or prefixed)[0]
    return None


def _headings(file: Path) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = None if fenced else _HEADING.match(line)
        if heading:
            found.append((number, heading["text"]))
    return found


def _opens(heading: str, cited: str) -> bool:
    start = heading.casefold()
    asked = cited.casefold()
    return start.startswith(asked) and not start[len(asked):len(asked) + 1].isalnum()


def section(skill: Path, cited: str) -> Section | None:
    """The heading of *skill* that opens with the words *cited*, in `SKILL.md` before any other file."""
    files = [skill / "SKILL.md", *sorted(file for file in skill.rglob("*.md") if file.name != "SKILL.md")]
    for file in files:
        for number, heading in _headings(file):
            if _opens(heading, cited):
                return Section(heading, file, number)
    return None


def placement_script(skill: Path) -> Path | None:
    """The script *skill* ships to say where code goes, when it ships one."""
    script = skill / PLACEMENT_SCRIPT
    return script if script.is_file() else None


def verifier_script(skill: Path) -> Path | None:
    """The script *skill* ships to verify code shape against claims, when it ships one."""
    script = skill / VERIFIER_SCRIPT
    return script if script.is_file() else None
