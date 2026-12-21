"""A guard folder's files, and the files its build stages, as the home install reads them."""

from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

NOT_INSTALLED = {"tests", "__pycache__"}


def folder_files(folder: Path) -> dict[Path, Path]:
    """The files of *folder* a guard installs, by their path inside it."""
    files: dict[Path, Path] = {}
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder)
        hidden = any(part.startswith(".") for part in rel.parts)
        if path.is_dir() or hidden or NOT_INSTALLED.intersection(rel.parts):
            continue
        files[rel] = path
    return files


def posix_shell() -> str:
    """The `sh` a build runs in. Git for Windows carries one in its own folder and puts only `git` on the PATH."""
    found = shutil.which("sh")
    if found:
        return found
    git = shutil.which("git")
    beside = Path(git).parent.parent / "bin" / "sh.exe" if git else None
    if beside is None or not beside.is_file():
        raise SystemExit("error: a guard's build is written for sh, and this machine has none. Install Git, which carries it.")
    return str(beside)


def built_files(name: str, folder: Path, build: str, staging: Path) -> dict[Path, Path]:
    """The files the build of guard *name* writes into *staging*, run from the guard's *folder*."""
    command = build.replace("{target}", shlex.quote(str(staging)))
    done = subprocess.run([posix_shell(), "-c", command], cwd=folder, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()[-2000:]
        raise SystemExit(
            f"error: the build of guard {name!r} exited {done.returncode}, so nothing was written.\n"
            f"  build: {build}\n{said}"
        )
    return folder_files(staging)


def staged_text(name: str, rel: Path, path: Path) -> str:
    """The text of a file the build staged, refused when it is not UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise SystemExit(
            f"error: the build of guard {name!r} wrote {rel.as_posix()}, which is not UTF-8 text. "
            "farrier installs text files only."
        ) from None
