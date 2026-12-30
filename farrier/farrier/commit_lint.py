"""The scan an agent's commit runs over the rule files its installed skills ship."""

from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from farrier.frontmatter import frontmatter_mapping
from farrier.lint_rules import DEADLINE, ENGINE, Match, ScanFailed, declared, engine, scan
from farrier.outputs import CheckSource, ListedCheck, installed_file
from farrier.repo_checks import CONFIG
from farrier.sources import public_name
from farrier.sync import farrier_executable

TABLE = "commit-lint"
BASE_ENV = "AGENT_CHECKS_BASE"
BATCH = 200
REFUSED, COULD_NOT_JUDGE = 1, 2
HUNK = re.compile(r"^@@ -\S+ \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")


def add_lint_parser(sub: Any) -> None:
    """Register ``farrier lint`` on *sub*."""
    lint_p = sub.add_parser("lint", help="Scan the lines a commit adds or changes with the rule files of the installed skills, as an agent commit check")
    lint_p.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root the commit lands in (default: cwd)")
    lint_p.add_argument("--rules", action="append", default=[], metavar="SKILL=FILE", help="One skill's rule file; repeat per skill")
    lint_p.add_argument("paths", nargs="*", help="The paths the commit names; without them every staged file is scanned")


def lint_check(repo: Path, sources: list[CheckSource]) -> ListedCheck | None:
    """The one commit check that scans with every rule file *sources* declare, or None when none does."""
    rules: list[str] = []
    for prefix, source, folders in sources:
        run = declared(frontmatter_mapping(source.path.read_text(encoding="utf-8")))
        if run is not None:
            owner = public_name(prefix, source)
            rules.append(f"{owner}={installed_file(owner, run, folders, source)}")
    if not rules:
        return None
    named = [part for rule in dict.fromkeys(rules) for part in ("--rules", rule)]
    return ListedCheck("farrier", shlex.join([farrier_executable(), "lint", "--repo", str(repo), *named]))


def changed_lines(repo: Path, pathspecs: list[str]) -> dict[str, list[range]]:
    """Per file still on disk, the lines the work since the base adds or changes, narrowed to *pathspecs* when given."""
    base = [os.environ[BASE_ENV]] if os.environ.get(BASE_ENV) else []
    patch = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "core.quotePath=false", "diff", "--cached", "--unified=0",
            "--diff-filter=ACMR", "--no-color", "--no-ext-diff", *base, "--", *pathspecs,
        ],
        capture_output=True, text=True, check=False, timeout=DEADLINE,
    )
    if patch.returncode != 0:
        raise ScanFailed(patch.stderr.strip())
    changed: dict[str, list[range]] = {}
    name = ""
    for line in patch.stdout.splitlines():
        if line.startswith("+++ "):
            name = line[4:].strip().strip('"').removeprefix("b/")
        elif (hunk := HUNK.match(line)) and name:
            start, count = int(hunk["start"]), int(hunk["count"] or 1)
            changed.setdefault(name, []).append(range(start, start + count))
    return {file: lines for file, lines in changed.items() if (repo / file).is_file()}


def _touches(match: Match, changed: dict[str, list[range]]) -> bool:
    return any(lines.start <= match.end and match.line < lines.stop for lines in changed.get(match.file, []))


def waivers(repo: Path) -> dict[str, dict[str, str]]:
    """Per rule, the files ``[commit-lint.allow.RULE]`` waives, each with its written reason."""
    path = repo / CONFIG
    if not path.is_file():
        return {}
    allow = tomllib.loads(path.read_text(encoding="utf-8")).get(TABLE, {}).get("allow", {})
    return {
        rule: {file: reason for file, reason in files.items() if isinstance(reason, str) and reason.strip()}
        for rule, files in allow.items()
        if isinstance(files, dict)
    }


def _glob_matches(path: str, pattern: str) -> bool:
    """Whether a repo-relative POSIX *path* matches an exact path or glob (*, ?, **)."""
    norm_path = path.replace("\\", "/")
    norm_pat = pattern.replace("\\", "/")
    if norm_path == norm_pat:
        return True
    if not any(ch in norm_pat for ch in "*?"):
        return False
    parts: list[str] = ["^"]
    index, length = 0, len(norm_pat)
    while index < length:
        if norm_pat[index:index + 3] == "**/":
            parts.append("(?:.+/)?")
            index += 3
        elif norm_pat[index:index + 2] == "**":
            parts.append(".*")
            index += 2
        elif norm_pat[index] == "*":
            parts.append("[^/]*")
            index += 1
        elif norm_pat[index] == "?":
            parts.append("[^/]")
            index += 1
        else:
            parts.append(re.escape(norm_pat[index]))
            index += 1
    parts.append("$")
    return re.match("".join(parts), norm_path) is not None


def _waived(match: Match, waived: dict[str, dict[str, str]]) -> bool:
    return any(_glob_matches(match.file, pattern) for pattern in waived.get(match.rule, ()))


def _line(owner: str, match: Match) -> str:
    note = f" ({match.note})" if match.note else ""
    return f"  {match.file}:{match.line}: {match.message}{note} [{owner}: {match.rule}]"


def run_lint(args: argparse.Namespace) -> int:
    """`farrier lint` — refuse the commit when a line it adds or changes matches a rule of an installed skill."""
    repo = args.repo.resolve()
    tool = engine()
    if tool is None:
        print(
            f"farrier lint: `{ENGINE}` is not installed, so the skills' rules cannot judge this commit. "
            "Reinstall farrier, or run `pipx install ast-grep-cli`.",
            file=sys.stderr,
        )
        return COULD_NOT_JUDGE
    try:
        changed = changed_lines(repo, args.paths)
        files = sorted(changed)
        waived = waivers(repo)
        lines: list[str] = []
        for named in args.rules if files else []:
            owner, _, rules = named.partition("=")
            for start in range(0, len(files), BATCH):
                lines.extend(
                    _line(owner, match)
                    for match in scan(tool, Path(rules), repo, files[start:start + BATCH])
                    if _touches(match, changed) and not _waived(match, waived)
                )
    except (ScanFailed, subprocess.TimeoutExpired, OSError, tomllib.TOMLDecodeError) as exc:
        print(f"farrier lint: could not judge this commit:\n{exc}", file=sys.stderr)
        return COULD_NOT_JUDGE
    if not lines:
        return 0
    print(
        "farrier lint: the commit breaks a rule of an installed skill.\n" + "\n".join(lines) + "\n"
        f"Fix the code and stage it again. When the rule is wrong for a file, add the file with a "
        f"written reason under [{TABLE}.allow.RULE] in {CONFIG}.",
        file=sys.stderr,
    )
    return REFUSED
