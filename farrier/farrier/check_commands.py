"""`farrier checks` lists the commit checks of a repository, and `farrier checks all` runs them over everything since a commit."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from farrier import layers
from farrier.commit_lint import BASE_ENV, lint_check
from farrier._vendor.stablemate_core.config import load_home_config
from farrier.layers import resolve_library_dir, set_layers
from farrier.manifest import Manifest, locate_manifest, read_manifest
from farrier.naming import repo_prefix
from farrier.outputs import check_sources, commit_checks
from farrier.repo_checks import CONFIG, declared_command, repo_checks
from farrier.sync import sync_command

DEFAULT_BRANCHES = ("origin/HEAD", "origin/main", "origin/master")
FAILED, UNJUDGED = 1, 2


@dataclass(frozen=True)
class CheckFailure:
    """One check that refused the work, with everything it printed."""

    command: str
    output: str


def add_checks_parser(sub: Any) -> None:
    """Register ``farrier checks`` and ``farrier checks all`` on *sub*."""
    checks_p = sub.add_parser("checks", help="List the checks a finished change must pass in this repo")
    checks_p.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root to judge (default: cwd)")
    actions = checks_p.add_subparsers(dest="checks_action")
    all_p = actions.add_parser("all", help="Run every check over the work since a commit, and report all that fail")
    all_p.add_argument("--repo", type=Path, default=argparse.SUPPRESS, help="Repository root to judge (default: cwd)")
    all_p.add_argument("--since", metavar="REF", help="The commit the work started from (default: where it left the default branch)")
    all_p.add_argument("--json", action="store_true", help="Print the failures as a JSON list of command and output")
    all_p.add_argument("paths", nargs="*", help="Judge these paths only")


def library_checks(repo: Path) -> list[str]:
    """The commands *repo*'s selected skills and policies declare. Raises SystemExit when its agents.yml cannot be resolved."""
    config_file = locate_manifest(repo)
    config = read_manifest(config_file) if config_file else Manifest()
    set_layers(resolve_library_dir(None))
    if not layers.LAYERS:
        return []
    sources = check_sources(repo, config, load_home_config(), Path.home(), repo_prefix(repo, config.repo))
    listed = [check.command for check in commit_checks(sources)]
    lint = lint_check(repo, sources)
    return [
        *([sync_command(repo)] if config_file is not None else []),
        *listed,
        *([lint.command] if lint else []),
    ]


def declared_checks(repo: Path) -> list[str]:
    """The commands *repo* declares for itself. Raises SystemExit when its file cannot be read."""
    try:
        return [declared_command(check.run) for check in repo_checks(repo)]
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit(f"{CONFIG}: {exc}") from exc


def _git(repo: Path, *args: str) -> str | None:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def start_of_work(repo: Path) -> str | None:
    """Where HEAD left the default branch, HEAD itself without a remote, or None in a repository with no commit."""
    for branch in DEFAULT_BRANCHES:
        if base := _git(repo, "merge-base", "HEAD", branch):
            return base
    return _git(repo, "rev-parse", "--verify", "-q", "HEAD")


def run_check(repo: Path, command: str, base: str | None, paths: list[str]) -> subprocess.CompletedProcess[str]:
    """Run one check to its end from the root of *repo*, told which commit to compare with."""
    env = {name: value for name, value in os.environ.items() if name != BASE_ENV}
    if base:
        env[BASE_ENV] = base
    cmd: str | list[str] = ["/bin/sh", "-c", f'{command} "$@"', "sh", *paths] if paths else command
    return subprocess.run(
        cmd, shell=not paths, cwd=repo, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", check=False,
    )


def failing_checks(repo: Path, base: str | None, paths: list[str]) -> list[CheckFailure]:
    """Every check of *repo* that refuses the work since *base*. The drift check goes first, because it stages what it repairs."""
    repair = sync_command(repo)
    found: list[CheckFailure] = []
    for command in [*library_checks(repo), *declared_checks(repo)]:
        ran = run_check(repo, command, base, [] if command == repair else paths)
        output = ran.stdout.strip()
        if ran.returncode != 0:
            found.append(CheckFailure(command, output or f"exit code {ran.returncode}, with no output"))
        elif command == repair and output:
            print(output, file=sys.stderr)
    return found


def _warn_unjudged(repo: Path, paths: list[str]) -> None:
    left = _git(repo, "status", "--porcelain", "--", *paths) or ""
    count = sum(1 for line in left.splitlines() if line.startswith("??") or line[1:2] not in (" ", ""))
    if count:
        print(f"{count} changed files are neither staged nor committed, so most checks did not read them.", file=sys.stderr)


def _run_all(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    base = _git(repo, "rev-parse", "--verify", "-q", f"{args.since}^{{commit}}") if args.since else start_of_work(repo)
    if args.since and base is None:
        print(f"farrier checks all: {args.since} names no commit of {repo}.", file=sys.stderr)
        return UNJUDGED
    try:
        failed = failing_checks(repo, base, args.paths)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return UNJUDGED
    _warn_unjudged(repo, args.paths)
    if args.json:
        print(json.dumps([asdict(failure) for failure in failed]))
    else:
        for failure in failed:
            print(f"FAIL {failure.command}\n{failure.output}\n")
        judged = f"the work since {base[:12]}" if base else "the staged files"
        print(f"Checks that refuse {judged}: {len(failed)}." if failed else f"Every check passes on {judged}.")
    return FAILED if failed else 0


def _list(repo: Path) -> int:
    for listing in (library_checks, declared_checks):
        try:
            for command in listing(repo):
                print(command)
        except SystemExit as exc:
            print(f"Some checks are not listed: {exc}", file=sys.stderr)
    return 0


def run_checks(args: argparse.Namespace) -> int:
    """`farrier checks`, one command per line, or `farrier checks all`, which runs them."""
    return _run_all(args) if args.checks_action == "all" else _list(args.repo.resolve())
