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
    """The valid ``[[commit-checks]]`` entries of *repo*, each a ``run`` command line and a ``budget``."""
    path = repo / CONFIG
    if not path.is_file():
        return []
    entries = tomllib.loads(path.read_text(encoding="utf-8")).get(TABLE)
    if entries is None:
        return []
    checks = checks_for(CONFIG, {"commit_checks": entries})
    if not isinstance(entries, list) or len(checks) != len(entries):
        print(
            f"{CONFIG}: each [[{TABLE}]] entry needs `run`, a command line, and `budget`, "
            "its usual cost in seconds as a positive number. An entry without both is not listed.",
            file=sys.stderr,
        )
    return checks


def print_repo_checks(repo: Path) -> None:
    """Print one ``<command>\t<budget>`` line per check *repo* declares, after the library's."""
    try:
        checks = repo_checks(repo)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"Listed no repository commit checks: {CONFIG}: {exc}", file=sys.stderr)
        return
    for check in checks:
        print(f"{declared_command(check.run)}\t{check.budget:g}")
