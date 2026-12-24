"""The commit checks a repository declares for itself in ``.agent-checks.toml``."""

from __future__ import annotations

import shlex
import sys
import tomllib
from pathlib import Path

from farrier.skill_hooks import CommitCheck, checks_for

CONFIG = ".agent-checks.toml"
TABLE = "commit-checks"


def declared_command(run: str) -> str:
    """*run* as one shell command, which reads the commit's pathspecs only where it writes ``"$@"``."""
    return f"sh -c {shlex.quote(run)} commit-check"


def repo_checks(repo: Path) -> list[CommitCheck]:
    """The valid ``[[commit-checks]]`` entries of *repo*, each with a ``run`` command line."""
    path = repo / CONFIG
    if not path.is_file():
        return []
    entries = tomllib.loads(path.read_text(encoding="utf-8")).get(TABLE)
    if entries is None:
        return []
    checks = checks_for(CONFIG, {"commit_checks": entries})
    if not isinstance(entries, list) or len(checks) != len(entries):
        print(
            f"{CONFIG}: each [[{TABLE}]] entry needs `run`, a command line. "
            "An entry without one is not run.",
            file=sys.stderr,
        )
    return checks
