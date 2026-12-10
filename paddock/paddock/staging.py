"""Staging a benchmark's data: build each folder of its plain files into a repository in a round's workspace."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

from paddock import names
from paddock.errors import RunError
from paddock.loader import Benchmark

logger = logging.getLogger(__name__)

FIXED_DATE = "2000-01-01T00:00:00+00:00"
IDENTITY = {
    "GIT_AUTHOR_NAME": "paddock",
    "GIT_AUTHOR_EMAIL": "paddock@localhost",
    "GIT_AUTHOR_DATE": FIXED_DATE,
    "GIT_COMMITTER_NAME": "paddock",
    "GIT_COMMITTER_EMAIL": "paddock@localhost",
    "GIT_COMMITTER_DATE": FIXED_DATE,
}


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=False)


def build_repo(files: Path, stage: Path) -> None:
    """Copy the plain files of *files* into *stage* and commit them, so the same files give the same commit."""
    shutil.copytree(files, stage, symlinks=True)
    env = {**os.environ, **IDENTITY}
    for args in (
        ("init", "--quiet", "--initial-branch", "main"),
        ("add", "--all", "--force"),
        ("-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
         "commit", "--quiet", "--no-verify", "--allow-empty", "-m", f"{files.name} as the benchmark ships it"),
    ):
        done = subprocess.run(["git", *args], cwd=str(stage), env=env, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise RunError(f"could not build {stage} from {files}: git {args[0]}: {done.stderr.strip()}")


def copy_data(data: Path, stage: Path) -> None:
    """Build each folder of *data* into a repository of the same name under *stage*."""
    stage.mkdir(parents=True)
    for child in names.repo_children(data):
        build_repo(child, stage / child.name)


def check_data(benchmark: Benchmark) -> None:
    """Refuse a `bench/` with no folder, or with a folder that carries its own git."""
    data = benchmark.data
    children = names.repo_children(data)
    if not children:
        raise RunError(f"benchmark {benchmark.name!r}: {data} holds no folder to stage as a repo")
    for child in children:
        if (child / ".git").exists():
            raise RunError(f"benchmark {benchmark.name!r}: {child} holds a .git, and a benchmark ships plain files")
