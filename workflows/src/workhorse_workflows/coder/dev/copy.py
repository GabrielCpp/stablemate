"""The lap's clone check: runs the code-structure skill's script and turns each copy into a finding."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from git.exc import GitError
from workhorse._vendor.stablemate_core.base_cache import cache_root
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.check import stored_check
from workhorse_workflows.coder.run_branch.story_base import story_change
from workhorse_workflows.coder.role.result import GateFinding
from workhorse_workflows.coder.dev.value import CopyCheck

SCRIPT_GLOB = "library/skills/**/code-structure/scripts/check_clones.py"
CHECK_TIMEOUT = 600
COINCIDENCE_CONFIG = ".agent-checks.toml"
WAIVER_HEADER = "[[check-clones.coincidence]]"

REPAIR = (
    "extract the repeated code to one owner both callers use, in this change "
    "(code-structure rule 2.12). When the two genuinely change for different reasons, "
    "return blocked so a human can approve a coincidence entry instead of editing "
    f"{COINCIDENCE_CONFIG}."
)
CROSS_BUILD_REPAIR = (
    "extract the repeated code to a library the repository's workspace lists and each build "
    "declares, in this change (code-structure rule 2.13). When the repository has no workspace, "
    "or a build context, CI path filter or deploy has to widen, and no product page or service decision "
    "covers it, propose the library and return blocked instead. When the two genuinely change for "
    f"different reasons, return blocked so a human can approve a coincidence entry instead of editing {COINCIDENCE_CONFIG}."
)
TEST_REPAIR = (
    "move the repeated setup to one shared test helper both test files use, in this change "
    "(testing rule 14). When the two genuinely change for different reasons, return blocked "
    f"so a human can approve a coincidence entry instead of editing {COINCIDENCE_CONFIG}."
)
WAIVER_REPAIR = (
    f"remove the added {WAIVER_HEADER} block from {COINCIDENCE_CONFIG}. Extract the repeated "
    "code to one owner, or return blocked so a human can review and approve a coincidence entry."
)
PROBLEM_REPAIR = "give the entry two different reasons, one per file, or remove it"


def check_script(library_dirs: tuple[str, ...]) -> Path | None:
    """The first layer's copy of the clone check script, in layer order."""
    for layer in library_dirs:
        for candidate in sorted(Path(layer).glob(SCRIPT_GLOB)):
            if candidate.is_file():
                return candidate
    return None


def repositories(roots: list[str]) -> list[Path]:
    """The repository each root sits in, each named once."""
    seen: list[Path] = []
    for root in roots:
        if not root:
            continue
        done = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        top = Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else Path(root)
        if top not in seen:
            seen.append(top)
    return seen


def _run(script: Path, root: Path, base: str, paths: list[str]) -> dict:
    env = {**os.environ, "STABLEMATE_CACHE_DIR": str(cache_root())}
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(script), "--root", str(root), "--base", base, "--json", *(["--", *paths] if paths else [])],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkflowFailed(
            f"the clone check did not finish in {root} within {CHECK_TIMEOUT} s"
        ) from exc
    report = None
    if done.returncode in (0, 1):
        try:
            report = json.loads(done.stdout)
        except json.JSONDecodeError:
            report = None
    if not isinstance(report, dict):
        raise WorkflowFailed(
            f"the clone check could not run in {root}:\n{done.stderr.strip()}"
        )
    return report


def _named(side: dict) -> str:
    return f"{side['path']}:{side['start']}-{side['end']}"


def _pair_finding(repo: Path, pair: dict) -> GateFinding:
    added, existing = pair["added"], pair["existing"]
    sits = f" The copy sits in {added['unit']}." if added.get("unit") else ""
    unit = f" ({existing['unit']})" if existing.get("unit") else ""
    builds = (added.get("build"), existing.get("build"))
    across = builds[0] is not None and builds[1] is not None and builds[0] != builds[1]
    split = f" The two sit in separate builds, {builds[0]} and {builds[1]}." if across else ""
    return GateFinding(
        target=f"{repo.name}/{_named(added)}",
        issue=(
            f"this story added a copy of {_named(existing)}{unit}, {pair['lines']} lines.{sits}{split} "
            "The two will change for the same reason and get fixed in one place only."
        ),
        repair=CROSS_BUILD_REPAIR if across else TEST_REPAIR if pair.get("tests") else REPAIR,
    )


def _immutable_tests(spec_dir: str, repo: Path) -> set[str]:
    if not spec_dir:
        return set()
    record = stored_check(spec_dir)
    if record is None:
        return set()
    resolved = str(repo.resolve())
    found: set[str] = set()
    for root, paths in record.tests.items():
        if str(Path(root).resolve()) == resolved:
            found.update(paths)
    return found


def _added_waivers(repo: Path, base: str) -> int:
    done = subprocess.run(
        ["git", "diff", base, "--unified=0", "--", COINCIDENCE_CONFIG],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return 0
    return sum(1 for line in done.stdout.splitlines() if line.startswith(f"+{WAIVER_HEADER}"))


@blueprint.node
def check_copies(
    logger: logging.Logger,
    roots: list[str],
    story_slug: str = "",
    story_id: str = "",
    library_dirs: tuple[str, ...] = (),
    spec_dir: str = "",
) -> CopyCheck:
    """Findings for each copy this story added in the first repository that has one."""
    script = check_script(library_dirs)
    if script is None:
        searched = ", ".join(library_dirs) or "no library layer"
        raise WorkflowFailed(
            f"no {SCRIPT_GLOB} in any library layer searched: {searched}"
        )
    refs = tuple(dict.fromkeys(ref for ref in (story_id, story_slug) if ref))
    for repo in repositories(roots):
        try:
            change = story_change(repo, refs)
        except (GitError, ValueError) as exc:
            raise WorkflowFailed(f"the clone check found no story base in {repo}: {exc}") from exc
        if change.narrowed and not change.files:
            logger.info("clone check in %s, %s: no file changed", repo, change.reading)
            continue
        immutable = _immutable_tests(spec_dir, repo)
        report = _run(script, repo, change.base, list(change.files) if change.narrowed else [])
        findings = [
            _pair_finding(repo, pair)
            for pair in report.get("pairs", [])
            if pair["added"]["path"] not in immutable and pair["existing"]["path"] not in immutable
        ]
        waivers = _added_waivers(repo, change.base)
        if waivers:
            findings.append(
                GateFinding(
                    target=f"{repo.name}/{COINCIDENCE_CONFIG}",
                    issue=f"this story added {waivers} {WAIVER_HEADER} waiver(s) to {COINCIDENCE_CONFIG}.",
                    repair=WAIVER_REPAIR,
                )
            )
        findings += [
            GateFinding(
                target=f"{repo.name}/{COINCIDENCE_CONFIG}",
                issue=str(problem),
                repair=PROBLEM_REPAIR,
            )
            for problem in report.get("problems", [])
        ]
        logger.info("clone check in %s, %s: %d finding(s)", repo, change.reading, len(findings))
        if findings:
            return CopyCheck(findings=findings, cwd=str(repo))
    return CopyCheck()


__all__ = ["check_copies", "check_script", "repositories"]
