"""What the type checks share: the scope the repository sets, the index as a scratch tree, and one run of a checker in it.

A check judges the staged ``.py`` files, or the whole tree the index holds when
``.agent-checks.toml`` sets ``scope = "tree"`` in the check's table. Either way the checker
runs in an export of the index, under the config that export carries, and the root's
``.venv`` supplies the third-party imports. Findings go to stderr.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path

from check_ruff_staged import _git, refuse, staged_python

CONFIG = ".agent-checks.toml"
SCOPES = ("staged", "tree")

Command = Callable[[Path, Path, list[str]], list[str]]


def scope(table: str) -> str:
    """The scope the staged ``.agent-checks.toml`` sets under *table*, ``staged`` when it sets none."""
    shown = subprocess.run(["git", "show", f":{CONFIG}"], capture_output=True, check=False)
    if shown.returncode != 0:
        return "staged"
    value = tomllib.loads(shown.stdout.decode("utf-8")).get(table, {}).get("scope", "staged")
    if value not in SCOPES:
        raise SystemExit(f"{CONFIG} sets [{table}] scope = {value!r}. Accepted: {', '.join(SCOPES)}.")
    return value


def changes_python(pathspecs: list[str]) -> bool:
    out = _git("diff", "--cached", "--name-only", "-z", "--", *pathspecs)
    return any(path.endswith(".py") for path in out.decode("utf-8", errors="replace").split("\0"))


def targets(mode: str, pathspecs: list[str]) -> list[str] | None:
    """The paths the checker is handed: none for the whole tree, or ``None`` when the commit has nothing to judge."""
    if mode == "tree":
        return [] if changes_python(pathspecs) else None
    return staged_python(pathspecs) or None


def tool_command(root: Path, name: str) -> list[str] | None:
    for venv in (root / ".venv" / "bin" / name, root / ".venv" / "Scripts" / f"{name}.exe"):
        if venv.is_file():
            return [str(venv)]
    found = shutil.which(name)
    if found:
        return [found]
    if shutil.which("uv"):
        return ["uv", "run", "--quiet", name]
    return None


def export_index(root: Path, target: Path) -> None:
    subprocess.run(
        ["git", "checkout-index", "-a", f"--prefix={target}/"], cwd=root, capture_output=True, check=True
    )


def member_roots(root: Path) -> list[str]:
    found: list[str] = []
    venv = root / ".venv"
    for pth in sorted([*venv.glob("lib/python*/site-packages/*.pth"), *venv.glob("Lib/site-packages/*.pth")]):
        for line in pth.read_text(encoding="utf-8", errors="replace").splitlines():
            entry = line.strip()
            if not entry or entry.startswith(("#", "import ")):
                continue
            try:
                relative = (root / entry).resolve().relative_to(root.resolve())
            except ValueError:
                continue
            if str(relative) != "." and (root / relative).is_dir() and relative.as_posix() not in found:
                found.append(relative.as_posix())
    return found


def judge(name: str, command: Command, pathspecs: list[str]) -> int:
    """Run the checker *name* over what the commit's scope asks for, and refuse the commit on a finding."""
    mode = scope(f"check-{name}")
    paths = targets(mode, pathspecs)
    if paths is None:
        return 0
    root = Path(_git("rev-parse", "--show-toplevel").decode().strip())
    tool = tool_command(root, name)
    if tool is None:
        print(f"{name} is not installed, so the commit's Python cannot be checked.", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix=f"index-{name}-") as tmp:
        scratch = Path(tmp).resolve()
        export_index(root, scratch)
        ran = subprocess.run([*tool, *command(root, scratch, paths)], cwd=scratch, capture_output=True, check=False)
    if ran.returncode == 0:
        return 0
    text = (ran.stdout + ran.stderr).decode("utf-8", errors="replace").replace(f"{scratch}/", "").strip()
    judged = "The committed tree fails" if mode == "tree" else "A staged Python file fails"
    return refuse(f"{judged} the repository's {name} config:", [text])
