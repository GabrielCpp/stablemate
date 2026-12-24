"""The review flow's nodes: its target, the checkout it must leave alone and its report."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from git.exc import GitError
from ostler.book.decisions import parse
from ostler.book.sources import story_commits
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.review.report import render
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.story_base import story_base, without_other_stories
from workhorse_workflows.coder.review.value import CheckoutState, RepoRange, ReviewOutcome, ReviewTarget
from workhorse_workflows.coder.work_item import Item
from workhorse_workflows.kit import (
    branch_exists,
    current_branch,
    find_book_root,
    head_sha,
    open_repo,
    resolve_workspace,
    show_file,
)
from workhorse_workflows.kit.agent_files import changed_paths, generated_paths

REPORT_MD = "review.md"
REPORT_JSON = "review.json"


def _stub_target(*_args: object, **_kwargs: object) -> ReviewTarget:
    """`resolve_review_target` under `--dry-run`: one repository with a change to read."""
    return ReviewTarget(
        repos=[RepoRange(path="/dry-run/repo", base="main", story_start="main", head="0" * 40, dirty=False)],
        workspace_paths=["/dry-run/repo"],
    )


def _stub_state(*_args: object, **_kwargs: object) -> CheckoutState:
    """`checkout_state` under `--dry-run`: one repository, unchanged between calls."""
    return CheckoutState(states={"/dry-run/repo": "dry-run"})


def _porcelain(path: str) -> str:
    return open_repo(path).git.status("--porcelain", "-uall")


def _ahead(path: str, base: str) -> int:
    return int(open_repo(path).git.rev_list("--count", f"{base}..HEAD").strip())


def _story_start(path: str, refs: tuple[str, ...]) -> tuple[str, bool]:
    """Where the story's own work starts in a repo, and whether any commit there carries the story."""
    start = story_base(Path(path), refs)
    return start, any(story_commits(path, ref) for ref in refs)


@blueprint.node(stub=_stub_target)
def resolve_review_target(
    logger: logging.Logger,
    story_id: str,
    story_path: str = "",
    spec_dir: str = "",
    story_slug: str = "",
    repo_dir: str = "",
    workspace: str = "",
    read: dict[str, str] | None = None,
) -> ReviewTarget:
    """Resolve each workspace repo's base and head, the base being the commit an earlier reading of the story ended at when there is one, keeping the repos that hold a change to read and naming each one left out."""
    repos: list[RepoRange] = []
    readable: list[str] = []
    skipped: list[str] = []
    found = False
    unreadable = False
    refs = tuple(dict.fromkeys(r for r in (story_id, story_slug) if r))
    for name, entry in resolve_workspace(workspace, repo_dir).items():
        path = entry["path"]
        if head_sha(path):
            readable.append(path)
        try:
            start, mine = _story_start(path, refs)
            ref = (read or {}).get(path, start)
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
            own, among = without_other_stories(Path(path), ref, refs) if refs else ([], 0)
            generated, changed = generated_paths(path, ref), changed_paths(path, ref)
        except (GitError, ValueError) as exc:
            logger.info("%s could not be read against %s, so it is not reviewed: %s", name, ref, exc)
            skipped.append(f"{name} was not reviewed: it could not be read against {ref}")
            unreadable = True
            continue
        if not ahead and not dirty:
            logger.info("%s holds nothing past %s", name, ref)
            continue
        if not mine and not dirty:
            logger.info("%s holds no commit of the story and no change", name)
            continue
        if among and not own and not dirty:
            logger.info("%s holds only other stories' commits past %s", name, ref)
            continue
        if changed and len(generated) == len(changed):
            logger.info("%s changed only files farrier wrote", name)
            continue
        if len(own) < among:
            logger.info("%s: reading %d of the %d commits past %s, the rest belong to other stories", name, len(own), among, ref)
        repos.append(
            RepoRange(
                path=path,
                base=ref,
                story_start=start,
                head=head_sha(path),
                dirty=dirty,
                commits=own if len(own) < among else [],
                generated=generated,
            )
        )
    if not found:
        raise WorkflowFailed("no repository of this run holds the ref the story starts at")
    return ReviewTarget(
        repos=repos,
        story_id=story_id,
        story_path=story_path,
        spec_dir=spec_dir,
        workspace_paths=readable,
        skipped=skipped,
        unreadable=unreadable,
    )


@blueprint.node
def written_decisions(
    logger: logging.Logger, story_id: str, repo_dir: str = "", read: dict[str, str] | None = None
) -> list[str]:
    """The decision files of the service books whose `story:` line names this story, less the ones that stand as an earlier reading ended at them."""
    root = find_book_root(repo_dir)
    pages = [p for p in sorted(root.glob("services/**/decisions/*.md")) if story_id in parse(str(p)).story.split()]
    home = book_repository(repo_dir)
    ended = (read or {}).get(home, "")
    fresh = [str(p) for p in pages if not ended or _changed_since(home, ended, p)]
    logger.info("the story wrote %d decision(s), %d of them since the last reading", len(pages), len(fresh))
    return fresh


def book_repository(repo_dir: str = "") -> str:
    """The checkout that holds the service books, or "" when no repository does."""
    try:
        return str(open_repo(find_book_root(repo_dir)).working_tree_dir or "")
    except GitError:
        return ""


def _changed_since(repository: str, commit: str, page: Path) -> bool:
    held = show_file(repository, commit, page.resolve().relative_to(Path(repository).resolve()).as_posix())
    return held is None or held.strip() != page.read_text(encoding="utf-8").strip()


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


def _save(folder: str, report: ReviewOutcome) -> Path:
    """`review.json` under `folder`, written as the report holds it."""
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    path = root / REPORT_JSON
    path.write_text(json.dumps(report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    return path


@blueprint.node
def write_review_report(logger: logging.Logger, report: ReviewOutcome, run_dir: str) -> ReviewOutcome:
    """Write `review.md` and `review.json` under the run directory."""
    path = _save(run_dir, report)
    path.with_name(REPORT_MD).write_text(render(report), encoding="utf-8")
    logger.info("wrote the review report to %s", path.with_name(REPORT_MD))
    return report


@blueprint.node
def record_review(logger: logging.Logger, report: ReviewOutcome, spec_dir: str, later: bool = False) -> ReviewOutcome:
    """Keep what the story's readings found as `review.json` in its spec dir, for the proof its pull requests open on. A later reading adds to the ones before it."""
    before = stored_review(spec_dir) if later else None
    if before is not None:
        report = report.model_copy(
            update={
                "cases": _joined(before.cases, report.cases),
                "remarks": _joined(before.remarks, report.remarks),
                "read": before.read | report.read,
            }
        )
    logger.info("recorded the review of the story in %s", _save(spec_dir, report))
    return report


def _joined(before: list[Item], found: list[Item]) -> list[Item]:
    """The items of both readings, each id once."""
    return list({item.id: item for item in [*before, *found]}.values())


def stored_review(spec_dir: str) -> ReviewOutcome | None:
    """The review a story's spec dir holds, or None when it holds none that reads."""
    path = Path(spec_dir) / REPORT_JSON
    try:
        return ReviewOutcome.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = [
    "REPORT_JSON",
    "REPORT_MD",
    "book_repository",
    "checkout_state",
    "record_review",
    "resolve_review_target",
    "stored_review",
    "write_review_report",
]
