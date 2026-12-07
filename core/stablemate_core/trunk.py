"""One rule for a repository's trunk, whatever branch its checkout holds."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import ConfigError
from .manifest import read_manifest

ORIGIN_HEAD = "refs/remotes/origin/HEAD"
ORIGIN_PREFIX = "refs/remotes/origin/"
LOCAL_NAMES = ("main", "master")
TIMEOUT_S = 10.0

_asked: set[Path] = set()


@dataclass(frozen=True, slots=True)
class Trunk:
    """The trunk's branch name and the ref to read it at: ``origin/NAME`` when origin has it, else ``NAME``."""

    name: str
    ref: str


def trunk(folder: Path, *, timeout: float = TIMEOUT_S) -> Trunk | None:
    """The trunk of the repository at *folder*, or None when nothing names one.

    The first of these wins: ``repo.base_branch`` in the repository's ``agents.yml`` when the
    repository holds that branch, the branch
    ``origin/HEAD`` names, the branch the remote reports as its HEAD (asked once per repository
    and process, and kept as ``origin/HEAD``), a local ``main``, a local ``master``.
    """
    top = _toplevel(folder, timeout)
    if top is None:
        return None
    name = _declared(top, timeout) or _origin_head(top, timeout) or _asked_remote(top, timeout) or _local(top, timeout)
    if name is None:
        return None
    return Trunk(name=name, ref=f"origin/{name}" if _exists(top, f"{ORIGIN_PREFIX}{name}", timeout) else name)


def _declared(top: Path, timeout: float) -> str | None:
    try:
        manifest = read_manifest(top)
    except ConfigError:
        return None
    name = manifest.repo.base_branch if manifest is not None else ""
    if not name or not any(_exists(top, f"{prefix}{name}", timeout) for prefix in ("refs/heads/", ORIGIN_PREFIX)):
        return None
    return name


def _origin_head(top: Path, timeout: float) -> str | None:
    target = _out(top, timeout, "symbolic-ref", "-q", ORIGIN_HEAD)
    if not target or not target.startswith(ORIGIN_PREFIX) or not _exists(top, target, timeout):
        return None
    return target.removeprefix(ORIGIN_PREFIX) or None


def _asked_remote(top: Path, timeout: float) -> str | None:
    if top in _asked or not _out(top, timeout, "remote", "get-url", "origin"):
        return None
    _asked.add(top)
    _out(top, timeout, "remote", "set-head", "origin", "--auto")
    return _origin_head(top, timeout)


def _local(top: Path, timeout: float) -> str | None:
    return next((name for name in LOCAL_NAMES if _exists(top, f"refs/heads/{name}", timeout)), None)


def _toplevel(folder: Path, timeout: float) -> Path | None:
    found = _out(folder, timeout, "rev-parse", "--show-toplevel")
    return Path(found).resolve() if found else None


def _exists(top: Path, ref: str, timeout: float) -> bool:
    return _out(top, timeout, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") is not None


def _out(cwd: Path, timeout: float, *args: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = done.stdout.strip()
    return out if done.returncode == 0 and out else None
