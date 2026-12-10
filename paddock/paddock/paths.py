"""Where a benchmark root keeps its benchmarks, and which checkout this package runs from."""

from __future__ import annotations

import os
from pathlib import Path

from paddock._vendor.stablemate_core.config import resolve_paddock_dir

WORKSPACE = Path("out", "running")
RESULTS = Path("out", "done")

HOME_CONFIG = "home-config.toml"
TASKS = "tasks.py"
DATA = "bench"


def root(start: Path | None = None) -> Path:
    """The benchmark repo the command runs in, else the benchmark root the home config names."""
    here = repo_root(start)
    return here if holds_benchmarks(here) else resolve_paddock_dir()


def holds_benchmarks(directory: Path) -> bool:
    """Whether a child folder of *directory* declares tasks."""
    return any(child.is_dir() and (child / TASKS).is_file() for child in directory.iterdir())


def benchmark_dir(root: Path, benchmark: str) -> Path:
    return root / benchmark


def repo_root(start: Path | None = None) -> Path:
    """The nearest ancestor of *start* holding a `.git`, or *start* itself if none does."""
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / ".git").exists():
            return candidate
    return here


def checkout_root() -> Path:
    """The stablemate checkout this package is imported from."""
    return repo_root(Path(__file__).parent)


def lock_file(name: str) -> Path:
    """The file a task's named lock is taken on, under the user's cache."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "paddock" / "locks" / f"{name}.lock"
