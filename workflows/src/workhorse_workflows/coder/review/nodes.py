"""The review flow's nodes: its target, the checkout it must leave alone and its report."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from git.exc import GitError
from ostler.book.sources import story_commits
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.review.report import render
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.branch import stack_start_ref
from workhorse_workflows.coder.run_branch.story_base import story_base, without_other_stories
from workhorse_workflows.coder.review.value import CheckoutState, RepoRange, ReviewOutcome, ReviewTarget, StoryReview
from workhorse_workflows.kit import (
    branch_exists,
    current_branch,
    head_sha,
    merge_base,
    open_repo,
    resolve_workspace,
    trunk_base,
)

REPORT_MD = "review.md"
REPORT_JSON = "review.json"


def _stub_target(*_args: object, **_kwargs: object) -> ReviewTarget:
    """`resolve_review_target` under `--dry-run`: one repository with a change to read."""
    return ReviewTarget(
        repos=[RepoRange(path="/dry-run/repo", base="main", head="0" * 40, dirty=False)],
        workspace_paths=["/dry-run/repo"],
    )


def _stub_state(*_args: object, **_kwargs: object) -> CheckoutState:
    """`checkout_state` under `--dry-run`: one repository, unchanged between calls."""
    return CheckoutState(states={"/dry-run/repo": "dry-run"})


def _porcelain(path: str) -> str:
    return open_repo(path).git.status("--porcelain", "-uall")


def _ahead(path: str, base: str) -> int:
    return int(open_repo(path).git.rev_list("--count", f"{base}..HEAD").strip())


def _start_of_change(path: str, declared: str) -> str:
    """The merge base of HEAD with the branch a repo declares as its base, or the trunk's when it declares none its checkout holds."""
    if declared:
        start = stack_start_ref(Path(path), declared)
        if start:
            return merge_base(path, "HEAD", start) or start
    return trunk_base(path)


def _story_start(path: str, refs: tuple[str, ...]) -> tuple[str, bool]:
    """Where the story's own work starts in a repo, and whether any commit there carries the story."""
    start = story_base(Path(path), refs)
    return start, any(story_commits(path, ref) for ref in refs)


@blueprint.node(stub=_stub_target)
def resolve_review_target(
    logger: logging.Logger,
    base: str = "",
    story_id: str = "",
    story_path: str = "",
    spec_dir: str = "",
    story_slug: str = "",
    repo_dir: str = "",
    workspace: str = "",
    bases: dict[str, str] | None = None,
    only: tuple[str, ...] = (),
) -> ReviewTarget:
    """Resolve each workspace repo's base and head, keeping the repos that hold a change to read and naming each one left out."""
    repos: list[RepoRange] = []
    readable: list[str] = []
    skipped: list[str] = []
    found = False
    unreadable = False
    refs = tuple(dict.fromkeys(r for r in (story_id, story_slug) if r))
    entries = {Path(p).name: {"path": p} for p in only} if only else resolve_workspace(workspace, repo_dir)
    for name, entry in entries.items():
        path = entry["path"]
        if head_sha(path):
            readable.append(path)
        mine = False
        if bases is not None and path not in bases:
            logger.info("%s has no base given, so it is not reviewed", name)
            continue
        try:
            if bases:
                ref = bases[path]
            elif base or not refs:
                ref = base or _start_of_change(path, entry.get("base_branch", ""))
            else:
                ref, mine = _story_start(path, refs)
        except (GitError, ValueError) as exc:
            logger.info("%s could not be read for the story, so it is not reviewed: %s", name, exc)
            skipped.append(f"{name} was not reviewed: it could not be read for the story")
            unreadable = True
            continue
        if not branch_exists(path, ref):
            logger.info("%s has no ref %s, so it is not reviewed", name, ref)
            skipped.append(f"{name} was not reviewed: it has no ref {ref}")
            continue
        found = True
        try:
            ahead = _ahead(path, ref)
            dirty = bool(_porcelain(path).strip())
            own, among = without_other_stories(Path(path), ref, refs) if refs and not base else ([], 0)
        except (GitError, ValueError) as exc:
            logger.info("%s could not be read against %s, so it is not reviewed: %s", name, ref, exc)
            skipped.append(f"{name} was not reviewed: it could not be read against {ref}")
            unreadable = True
            continue
        if not ahead and not dirty:
            logger.info("%s holds nothing past %s", name, ref)
            continue
        if refs and not base and bases is None and not mine and not dirty:
            logger.info("%s holds no commit of the story and no change", name)
            continue
        if among and not own and not dirty:
            logger.info("%s holds only other stories' commits past %s", name, ref)
            continue
        if len(own) < among:
            logger.info("%s: reading %d of the %d commits past %s, the rest belong to other stories", name, len(own), among, ref)
        repos.append(
            RepoRange(path=path, base=ref, head=head_sha(path), dirty=dirty, commits=own if len(own) < among else [])
        )
    if not found:
        raise WorkflowFailed(f"no repository of this run holds the ref {base or 'of its trunk'!r}")
    return ReviewTarget(
        repos=repos,
        story_id=story_id,
        story_path=story_path,
        spec_dir=spec_dir,
        workspace_paths=readable,
        skipped=skipped,
        unreadable=unreadable,
    )


def _digest(path: str, porcelain: str | None = None) -> str:
    """One hash over a repo's head, branch, status, diff against HEAD and untracked file contents."""
    repo = open_repo(path)
    status = _porcelain(path) if porcelain is None else porcelain
    digest = hashlib.sha256()
    for part in (head_sha(path), current_branch(path), status, repo.git.diff("HEAD")):
        digest.update(part.encode())
        digest.update(b"\0")
    for name in sorted(repo.untracked_files):
        digest.update(name.encode())
        digest.update(b"\0")
        try:
            digest.update((Path(path) / name).read_bytes())
        except OSError:
            digest.update(b"unreadable")
        digest.update(b"\0")
    return digest.hexdigest()


@blueprint.node(stub=_stub_state)
def checkout_state(logger: logging.Logger, paths: list[str]) -> CheckoutState:
    """A digest of each repository's head, branch and working tree, read and never changed."""
    porcelain = {path: _porcelain(path) for path in paths}
    states = {path: _digest(path, porcelain[path]) for path in paths}
    logger.info("read the checkout of %d repo(s)", len(states))
    return CheckoutState(states=states, porcelain=porcelain)


@blueprint.node
def write_review_report(logger: logging.Logger, report: ReviewOutcome, run_dir: str) -> ReviewOutcome:
    """Write `review.md` and `review.json` under the run directory."""
    root = Path(run_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / REPORT_MD).write_text(render(report), encoding="utf-8")
    (root / REPORT_JSON).write_text(
        json.dumps(report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
    )
    logger.info("wrote the review report to %s", root / REPORT_MD)
    return report


def _save(spec_dir: str, review: StoryReview) -> StoryReview:
    """`review.json` under the spec dir, written as the review holds it."""
    root = Path(spec_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / REPORT_JSON).write_text(json.dumps(review.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    return review


def stored_review(spec_dir: str) -> StoryReview | None:
    """The review a story's spec dir holds, or None when it holds none that reads."""
    path = Path(spec_dir) / REPORT_JSON
    try:
        return StoryReview.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@blueprint.node
def record_review(
    logger: logging.Logger, report: ReviewOutcome, heads: dict[str, str], spec_dir: str
) -> StoryReview:
    """Save a story's latest review report as `review.json` after every earlier one, with the head each repo was read to and the counts of this reading added to the earlier ones."""
    before = stored_review(spec_dir)
    held = before or StoryReview()
    review = StoryReview(
        summary=report.summary,
        report=report,
        earlier=[*held.earlier, held.report] if before else [],
        heads={**held.heads, **heads},
        first_heads={**heads, **held.first_heads},
        readings=held.readings + 1,
        confirmed=held.confirmed + len(report.defects),
        closed=held.closed + len(report.closed),
        remarks=held.remarks + len(report.remarks),
    )
    _save(spec_dir, review)
    logger.info("recorded the review of the story in %s", spec_dir)
    return review


__all__ = [
    "REPORT_JSON",
    "REPORT_MD",
    "checkout_state",
    "record_review",
    "resolve_review_target",
    "stored_review",
    "write_review_report",
]
