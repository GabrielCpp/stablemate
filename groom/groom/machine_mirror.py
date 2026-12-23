"""Groom's own copy of each run folder that lives on another machine."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from groom import store

MACHINES_DIR = "machines"


class PathRefused(Exception):
    """A file path a worker sent that does not stay inside its run's folder."""


def mirrors_root() -> Path:
    return store.db_path().parent / MACHINES_DIR


def mirror_dir(machine: str, workflow: str, run_id: str) -> Path:
    """Where groom keeps the copy of this run's folder, console output included."""
    return mirrors_root() / machine / run_id / f"{workflow}-{run_id}"


def folders() -> list[Path]:
    """The folder of every run copied here, each named after its run."""
    return sorted(folder for folder in mirrors_root().glob("*/*") if folder.is_dir())


def machine_of(run_dir: str) -> str:
    """The machine a run folder was copied from, "" for a run of this computer."""
    if not run_dir:
        return ""
    try:
        inside = Path(run_dir).relative_to(mirrors_root())
    except ValueError:
        return ""
    return inside.parts[0] if len(inside.parts) > 1 else ""


def write_chunk(mirror: Path, path: str, offset: int, data: bytes, *, last: bool) -> None:
    """Put one piece of a file in the copy, and end the file there when it is the last one."""
    relative = PurePosixPath(path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts or offset < 0:
        raise PathRefused(path)
    target = mirror.joinpath(*relative.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch()
    with target.open("r+b") as copy:
        copy.seek(offset)
        copy.write(data)
        if last:
            copy.truncate()
