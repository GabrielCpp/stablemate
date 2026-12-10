"""A run's name, and the folders it owns under a benchmark root."""

from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from paddock import paths

SHA_WIDTH = 12


@dataclass(frozen=True, slots=True)
class RunName:
    """`<benchmark>/<task>/<data commit>-<stablemate sha>/<n>`."""

    benchmark: str
    task: str
    data_commit: str
    stablemate: str
    n: int

    @property
    def key(self) -> str:
        return f"{self.data_commit[:SHA_WIDTH]}-{self.stablemate[:SHA_WIDTH]}"

    def run_id(self, *parts: str) -> str:
        """The workflow run id of this round, unique across rounds so groom keeps each round apart."""
        return "-".join((self.task, self.key, str(self.n), *parts))

    def relative(self) -> Path:
        return Path(self.benchmark, self.task, self.key, str(self.n))

    def __str__(self) -> str:
        return self.relative().as_posix()


def git_head(repo: Path) -> str:
    """HEAD of the repository at *repo*, or `""` when it is not one or has no commit."""
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo), capture_output=True, text=True, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def repo_children(data: Path) -> list[Path]:
    """The visible child directories of *data*, sorted by name."""
    if not data.is_dir():
        return []
    return sorted(child for child in data.iterdir() if child.is_dir() and not child.name.startswith("."))


def data_commit(data: Path) -> str:
    """A digest of every file in each folder of *data*, or `""` when it has no folder."""
    children = repo_children(data)
    if not children:
        return ""
    digest = hashlib.sha1()
    for child in children:
        for path in sorted(child.rglob("*")):
            if path.is_symlink():
                content = os.readlink(path).encode("utf-8")
            elif path.is_file():
                content = path.read_bytes()
            else:
                continue
            digest.update(f"{path.relative_to(data).as_posix()}\0{len(content)}\0".encode())
            digest.update(content)
    return digest.hexdigest()


def workspace_dir(root: Path, name: RunName) -> Path:
    return root / paths.WORKSPACE / name.relative()


def result_dir(root: Path, name: RunName) -> Path:
    return root / paths.RESULTS / name.relative()


def _taken(root: Path, name: RunName) -> int:
    highest = 0
    for tree in (paths.WORKSPACE, paths.RESULTS):
        parent = (root / tree / name.relative()).parent
        if parent.is_dir():
            highest = max([highest, *(int(p.name) for p in parent.iterdir() if p.name.isdigit())])
    return highest


def reserve(root: Path, name: RunName) -> RunName:
    """*name* with the next unused `n`, its workspace folder created."""
    n = _taken(root, name) + 1
    while True:
        claimed = RunName(name.benchmark, name.task, name.data_commit, name.stablemate, n)
        try:
            workspace_dir(root, claimed).mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            n += 1
            continue
        return claimed
