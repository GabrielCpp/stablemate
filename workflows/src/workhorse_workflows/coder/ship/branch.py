"""The PR boundary: one PR per repo from the run branch, left open for review; a repo with no origin keeps the branch unmerged."""
from __future__ import annotations

import logging
from pathlib import Path

from github import GithubException
from workhorse._vendor.stablemate_core import books, config as core_config
from workhorse_workflows.kit.worktrees import main_folder
from workhorse_workflows.coder.run_branch import commit
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch import base_branch as stacking
from workhorse_workflows.coder.run_branch.branch import (
    book_worktree,
    is_artifacts_repo,
    land_book,
    resolve_trunk,
)
from workhorse_workflows.coder.run_branch import record as delivery
from workhorse_workflows.coder.run_branch.record import read_record
from workhorse_workflows.coder.ship.value import RunPrs
from workhorse_workflows.kit import (
    find_docs_root,
    find_open_pr,
    find_repo_root,
    is_ancestor,
    local_branch_exists,
    origin_url,
    push_branch,
    resolve_github_token,
    resolve_repo,
    resolve_workspace,
    run_tool,
)

PR_BODY = "---\n*Opened by the coder workflow. It waits for CI to pass and leaves the merge to a reviewer.*"
_PROOF_START = "<!-- coder proof -->"
_PROOF_END = "<!-- coder proof ends -->"


@blueprint.node
def open_run_prs(
    logger: logging.Logger,
    branch: str = "",
    base_branch: str = "main",
    repo_dir: str = "",
    workspace: str = "",
    run_id: str = "",
    proof: str = "",
) -> RunPrs:
    """Push the run's branch and open or update its one PR in the docs repo and in every code repo it changed, each opening on `proof`."""
    if not branch:
        logger.info("no run branch — nothing to PR")
        return RunPrs()

    docs_root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    description = commit.describe(branch)

    pr_urls: list[str] = []
    repo_dirs: list[str] = []
    outcomes: list[str] = []
    failures: list[str] = []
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
        parent, base = _stack_base(logger, path, branch, base)
        title = commit.subject("feat", commit.scope(name), description)
        result, detail = _push_and_pr(logger, path, branch, base, title, proof, token)
        if result == "skipped":
            outcomes.append("failed")
            failures.append(detail or f"{name}: failed to push {branch} or open PR")
            continue
        outcomes.append("pr")
        if detail:
            pr_urls.append(detail)
            repo_dirs.append(str(path))
        if parent:
            stacked.append((name, path, parent))

    for name, path, parent in stacked:
        _link_stack(logger, name, path, parent, branch)
    _deliver_book(logger, repo_dir, branch, outcomes)
    return RunPrs(
        status="opened" if pr_urls else "skipped",
        pr_urls=pr_urls,
        repo_dirs=repo_dirs,
        failures=failures,
    )


def _stack_base(logger: logging.Logger, path: Path, branch: str, base: str) -> tuple[str, str]:
    """The branch this repo's PR targets and the parent it is stacked on: the parent where it has an open PR, else trunk. The branch is caught up with whichever it follows first."""
    record = read_record(path, branch)
    parent = record.parent if record is not None else ""
    if not parent:
        return "", base
    parent_pr = stacking.open_pr_of(path, parent)
    trunk = resolve_trunk(path) if base == parent else base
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
        targets.append((main_folder(docs_root).name, docs_root, base_branch or resolve_trunk(docs_root)))
    seen = {docs_root.resolve()}
    for name, info in repos.items():
        path = Path(info.get("path", ""))
        if not (path / ".git").exists() or path.resolve() in seen:
            continue
        seen.add(path.resolve())
        targets.append((name, path, resolve_trunk(path)))
    return targets


def _with_proof(body: str, proof: str) -> str:
    """`body` opening on `proof`. A proof it already holds is replaced where it stands, and the words around it stay."""
    if not proof:
        return body
    block = f"{_PROOF_START}\n{proof}\n{_PROOF_END}"
    before, start, rest = body.partition(_PROOF_START)
    _, end, after = rest.partition(_PROOF_END)
    return f"{before}{block}{after}" if start and end else f"{block}\n\n{body}".rstrip()


def _push_and_pr(
    logger: logging.Logger,
    repo_path: Path,
    branch: str,
    base: str,
    title: str,
    proof: str,
    token: str,
) -> tuple[str, str]:
    """Push one repo's run branch and open its PR: `(opened|exists|skipped, url_or_reason)`."""
    gh_repo, slug = resolve_repo(repo_path, token)
    if gh_repo is None:
        logger.warning(
            "%s: origin %s not a reachable github.com repo — skipping", repo_path.name, slug
        )
        return "skipped", f"{repo_path.name}: origin {slug} not a reachable github.com repo"

    held = stacking.on_origin_tip(repo_path, branch)
    lease = held if held and not stacking.ancestor(repo_path, held, branch) else None
    push_errors: list[str] = []
    if not push_branch(repo_path, token, branch, verify=False, force_lease=lease, errors=push_errors):
        detail = push_errors[0] if push_errors else "git push failed"
        logger.warning("push failed for %s in %s: %s", branch, repo_path.name, detail)
        return "skipped", f"{repo_path.name}: push of {branch} failed: {detail}"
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
        held = existing.body or ""
        if (body := _with_proof(held, proof)) != held:
            try:
                existing.edit(body=body)
            except GithubException as exc:
                logger.warning("the PR text of %s was not refreshed in %s: %s", branch, repo_path.name, exc)
        return "exists", existing.html_url

    try:
        pr = gh_repo.create_pull(base=base, head=branch, title=title, body=_with_proof(PR_BODY, proof))
    except GithubException as exc:
        logger.warning("PR create failed in %s: %s", repo_path.name, exc)
        return "skipped", f"{repo_path.name}: PR create failed: {exc}"

    logger.info("opened PR for %s → %s in %s", branch, base, repo_path.name)
    return "opened", pr.html_url


__all__ = [
    "open_run_prs",
]
