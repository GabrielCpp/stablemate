"""The commit checks a repo declares, run over the paths a workflow is about to commit, so a workflow's commit meets what an agent's commit meets."""
from __future__ import annotations

import json
import shlex
from pathlib import Path

from git import Repo
from git.exc import GitError

from workhorse_workflows.kit.git import open_repo, stage_paths
from workhorse_workflows.kit.tools import run_tool

COMMAND_ENV = "AGENT_COMMIT_COMMAND"
CWD_ENV = "AGENT_COMMIT_CWD"


def failing_checks(
    root: Path, since: str, pathspecs: tuple[str, ...] = (), env: dict[str, str] | None = None
) -> list[tuple[str, str]]:
    """The command and the output of every declared check that refuses the work of *root* since the commit *since*. Raises `OSError` when farrier is absent and `RuntimeError` when it gives no verdict."""
    ran = run_tool(["farrier", "checks", "all", "--repo", str(root), "--since", since, "--json", *pathspecs], root, env=env)
    try:
        return [(failure["command"], failure["output"]) for failure in json.loads(ran.stdout)]
    except json.JSONDecodeError as unread:
        raise RuntimeError(f"farrier gave no verdict on {root}: {(ran.stderr or ran.stdout).strip()}") from unread


def _has_staged(repo: Repo, pathspecs: tuple[str, ...]) -> bool:
    return bool(repo.git.diff("--cached", "--name-only", "--", *pathspecs).strip())


def unstage_paths(root: Path, pathspecs: tuple[str, ...]) -> None:
    """Leave *pathspecs* unstaged, as they were before the checks staged them."""
    try:
        repo = open_repo(root)
        repo.git.reset("-q", "--", *pathspecs)
    except GitError:
        return


def declared_checks_failure(root: Path, message: str, pathspecs: tuple[str, ...]) -> str:
    """Run the repo's declared commit checks over *pathspecs* as staged, and return what every failing one said, in order, each under the line that names its command. Empty when all pass.

    A failing check leaves *pathspecs* unstaged, as a refused commit does.
    """
    if not pathspecs:
        return ""
    try:
        repo = open_repo(root)
        stage_paths(repo, *pathspecs)
        if not repo.head.is_valid() or not _has_staged(repo, pathspecs):
            return ""
    except GitError as failed:
        return str(failed)
    env = {COMMAND_ENV: shlex.join(["git", "commit", "-m", message]), CWD_ENV: str(root)}
    try:
        failures = [
            f"commit check `{command}` refused the commit:\n{output}"
            for command, output in failing_checks(root, "HEAD", pathspecs, env)
        ]
    except OSError:
        return ""
    except RuntimeError as unread:
        failures = [str(unread)]
    if failures:
        repo.git.reset("-q", "--", *pathspecs)
    return "\n\n".join(failures)
