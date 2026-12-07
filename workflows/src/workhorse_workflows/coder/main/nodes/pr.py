"""The PR boundary: one PR per repo from the run branch, left open for review; a repo with no origin keeps the branch unmerged."""
from __future__ import annotations

import logging
from pathlib import Path

from github import GithubException
from ostler import Ostler, path as okf_path
from workhorse._vendor.stablemate_core import books, config as core_config
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.kit.worktrees import main_folder
from workhorse_workflows.coder.shared import commits
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared import stacking
from workhorse_workflows.coder.shared.branches import (
    book_worktree,
    is_artifacts_repo,
    land_book,
)
from workhorse_workflows.coder.shared import delivery
from workhorse_workflows.coder.shared.delivery import read_record
from workhorse_workflows.coder.shared.schemas.pr import RunPrs
from workhorse_workflows.kit import (
    branch_exists,
    find_docs_root,
    find_open_pr,
    find_repo_root,
    get_repo_config,
    is_ancestor,
    local_branch_exists,
    origin_url,
    push_branch,
    resolve_github_token,
    resolve_repo,
    resolve_workspace,
    run_tool,
)


@blueprint.node
def open_run_prs(
    logger: logging.Logger,
    branch: str = "",
    base_branch: str = "main",
    epic: str = "",
    story_path: str = "",
    story_slug: str = "",
    stories: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
    run_id: str = "",
) -> RunPrs:
    """Push the run's branch and open or update its one PR in the docs repo and in every code repo it changed."""
    if not branch:
        logger.info("no run branch — nothing to PR")
        return RunPrs()

    docs_root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    description = _run_description(docs_root, branch, epic, story_path, story_slug, run_id)
    reviews = _review_lines(docs_root, stories or [])
    default_body = _pr_body(stories or [], reviews=reviews)

    pr_urls: list[str] = []
    outcomes: list[str] = []
    stacked: list[tuple[str, Path, str]] = []
    for name, path, base in _targets(docs_root, base_branch, repos):
        if not local_branch_exists(path, branch):
            logger.info("%s: no %s, nothing to PR", name, branch)
            outcomes.append("none")
            continue
        if is_ancestor(path, branch, base):
            logger.info("%s: %s has nothing past %s, nothing to PR", name, branch, base)
            outcomes.append("none")
            continue
        if not origin_url(path):
            logger.info("%s: no origin remote — %s stays unmerged for the operator", name, branch)
            outcomes.append("local")
            continue
        token = resolve_github_token(path)
        if not token:
            logger.info("%s: no GitHub token — leaving %s for a manual PR", name, branch)
            outcomes.append("pr")
            continue
        parent, base = _stack_base(logger, path, name, branch, base, repos)
        title = commits.subject("feat", commits.scope(name), description)
        result, url = _push_and_pr(logger, path, branch, base, title, default_body, token)
        if result == "skipped":
            outcomes.append("failed")
            continue
        outcomes.append("pr")
        if url:
            pr_urls.append(url)
        if parent:
            stacked.append((name, path, parent))

    for name, path, parent in stacked:
        _link_stack(logger, name, path, parent, branch)
    _deliver_book(logger, repo_dir, branch, outcomes)
    return RunPrs(status="opened" if pr_urls else "skipped", pr_urls=pr_urls)


def _stack_base(logger: logging.Logger, path: Path, name: str, branch: str, base: str, repos: dict) -> tuple[str, str]:
    """The branch this repo's PR targets and the parent it is stacked on: the parent where it has an open PR, else trunk. The branch is caught up with whichever it follows first."""
    record = read_record(path, branch)
    parent = record.parent if record is not None else ""
    if not parent:
        return "", base
    parent_pr = stacking.open_pr_of(path, parent)
    trunk = _repo_base_branch(path, name, repos) if base == parent else base
    stacking.follow_parent(logger, path, branch, parent_pr, trunk)
    return (parent, parent) if parent_pr is not None else ("", trunk)


def _link_stack(logger: logging.Logger, name: str, path: Path, parent: str, branch: str) -> None:
    """Show the PR and its parent's as one stack; a missing extension or a refused link only warns."""
    try:
        done = run_tool(["gh", "stack", "link", parent, branch], path)
    except OSError as exc:
        logger.warning("%s: %s is not shown as a stack: gh did not run: %s", name, branch, exc)
        return
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        logger.warning("%s: %s is not shown as a stack on %s: %s", name, branch, parent, detail)


def _deliver_book(logger: logging.Logger, repo_dir: str, branch: str, outcomes: list[str]) -> None:
    """Deliver the book branch once the code is delivered: keep it for settle when the artifacts repository has an origin, else land it locally or keep it for `ostler book land`."""
    repo = find_repo_root(repo_dir)
    top = core_config.artifacts_toplevel()
    if books.book_in_repo(repo) or top is None:
        return
    if book_worktree(branch) is None:
        return
    if "failed" in outcomes:
        logger.warning("the code did not all land: keeping the book branch %s open", branch)
        return
    if origin_url(top):
        logger.info("the book branch %s stays for settle: ostler book land --branch %s", branch, branch)
        return
    if "pr" in outcomes or "local" in outcomes:
        logger.info("the book lands with the code: ostler book land --branch %s", branch)
        return
    land_book(logger, branch)


def _targets(docs_root: Path, base_branch: str, repos: dict) -> list[tuple[str, Path, str]]:
    """The docs repo against the run's base unless it is the artifacts repo, then each code repo against its own base."""
    targets: list[tuple[str, Path, str]] = []
    if not is_artifacts_repo(docs_root):
        targets.append((main_folder(docs_root).name, docs_root, base_branch))
    seen = {docs_root.resolve()}
    for name, info in repos.items():
        path = Path(info.get("path", ""))
        if not (path / ".git").exists() or path.resolve() in seen:
            continue
        seen.add(path.resolve())
        targets.append((name, path, _repo_base_branch(path, name, repos)))
    return targets


def _run_description(root: Path, branch: str, epic: str, story_path: str, story_slug: str, run_id: str = "") -> str:
    """The PR title's description: the story's title, else the epic's, else the run's id, else the branch name."""
    if story_path and story_slug:
        return commits.story_description(root, story_path, story_slug)
    if epic:
        name = okf_path.epic_slug_in(root, epic) or epic
        try:
            epic_md = okf_path.epic_dir_in(root, epic) / "epic.md"
            return commits.story_description(root, okf_path.display_path(root, epic_md), name)
        except (OSError, ValueError, RuntimeError):
            return commits.describe(name)
    if run_id:
        return commits.describe(f"coder run {run_id}")
    return commits.describe(branch)


def _review_lines(docs_root: Path, stories: list[str]) -> dict[str, str]:
    """The top line of each story's `review.json`, for the stories that have one."""
    facade = Ostler(docs_root)
    lines: dict[str, str] = {}
    for story in stories:
        try:
            held = stored_review(str(facade.spec_path(story)))
        except (OSError, ValueError):
            continue
        if held:
            lines[story] = held.summary
    return lines


def _pr_body(stories: list[str], *, reviews: dict[str, str] | None = None) -> str:
    """The PR description: the stories the run delivered with their review line, and that the PR waits for review."""
    parts = []
    if stories:
        found = reviews or {}
        parts.append(
            "## Stories\n\n"
            + "\n".join(f"- `{story}`: {found[story]}" if story in found else f"- `{story}`" for story in stories)
        )
    parts.append(
        "---\n*Opened by the coder workflow. It waits for CI to pass and leaves the merge "
        "to a reviewer.*"
    )
    return "\n\n".join(parts)


def _repo_base_branch(repo_path: Path, name: str, repos: dict, fallback: str = "main") -> str:
    """The repo's declared base branch, else the first of develop/main/master it has."""
    declared = get_repo_config(name, "base_branch", repos=repos)
    if declared:
        return declared
    for candidate in ("develop", "main", "master"):
        if branch_exists(repo_path, candidate):
            return candidate
    return fallback


def _push_and_pr(
    logger: logging.Logger,
    repo_path: Path,
    branch: str,
    base: str,
    title: str,
    body: str,
    token: str,
) -> tuple[str, str]:
    """Push one repo's run branch and open its PR: `(opened|exists|skipped, url)`."""
    gh_repo, slug = resolve_repo(repo_path, token)
    if gh_repo is None:
        logger.warning(
            "%s: origin %s not a reachable github.com repo — skipping", repo_path.name, slug
        )
        return "skipped", ""

    held = stacking.on_origin_tip(repo_path, branch)
    lease = held if held and not stacking.ancestor(repo_path, held, branch) else None
    if not push_branch(repo_path, token, branch, verify=False, force_lease=lease):
        logger.warning("push failed for %s in %s", branch, repo_path.name)
        return "skipped", ""
    delivery.set_flag(repo_path, branch, delivery.SETTLE, "")

    existing = find_open_pr(gh_repo, branch)
    if existing is not None:
        logger.info("PR already open for %s in %s", branch, repo_path.name)
        if existing.base.ref != base:
            try:
                existing.edit(base=base)
            except GithubException as exc:
                logger.warning("PR base edit to %s failed in %s: %s", base, repo_path.name, exc)
            else:
                logger.info("PR of %s now targets %s in %s", branch, base, repo_path.name)
        return "exists", existing.html_url

    try:
        pr = gh_repo.create_pull(base=base, head=branch, title=title, body=body)
    except GithubException as exc:
        logger.warning("PR create failed in %s: %s", repo_path.name, exc)
        return "skipped", ""

    logger.info("opened PR for %s → %s in %s", branch, base, repo_path.name)
    return "opened", pr.html_url


__all__ = [
    "open_run_prs",
]
