"""The review flow's nodes: the change to read, and the decisions the story wrote."""
from __future__ import annotations

import logging
from pathlib import Path

from git.exc import GitError
from ostler.book.decisions import parse
from ostler.book.sources import story_commits
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.story_base import named_start, story_base, without_other_stories
from workhorse_workflows.coder.review.value import RepoRange, ReviewPaths, ReviewTarget
from workhorse_workflows.kit import (
    active_branch,
    branch_exists,
    find_book_root,
    find_repo_root,
    head_sha,
    open_repo,
    resolve_workspace,
    short_sha,
)
from workhorse_workflows.kit.paths import artifacts_root
from workhorse_workflows.kit.agent_files import changed_paths, generated_paths

def _stub_target(*_args: object, **_kwargs: object) -> ReviewTarget:
    """`resolve_review_target` under `--dry-run`: one repository with a change to read."""
    return ReviewTarget(
        repos=[RepoRange(path="/dry-run/repo", base="main", head="0" * 40, dirty=False)],
        workspace_paths=["/dry-run/repo"],
    )


def _porcelain(path: str) -> str:
    return open_repo(path).git.status("--porcelain", "-uall")


def _ahead(path: str, base: str) -> int:
    return int(open_repo(path).git.rev_list("--count", f"{base}..HEAD").strip())


def _story_start(path: str, refs: tuple[str, ...], named: str) -> tuple[str, bool]:
    """Where the change starts in a repo, and whether any commit there carries the story."""
    start = named or story_base(Path(path), refs)
    return start, any(story_commits(path, ref) for ref in refs)


@blueprint.node(stub=_stub_target)
def resolve_review_target(
    logger: logging.Logger,
    story_id: str,
    story_path: str = "",
    spec_dir: str = "",
    story_slug: str = "",
    start: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> ReviewTarget:
    """Resolve each workspace repo's base and head, keeping the repos that hold a change to read and naming each one left out."""
    repos: list[RepoRange] = []
    readable: list[str] = []
    skipped: list[str] = []
    started: list[str] = []
    found = False
    unreadable = False
    story = tuple(dict.fromkeys(r for r in (story_id, story_slug) if r))
    for name, entry in resolve_workspace(workspace, repo_dir).items():
        path = entry["path"]
        if head_sha(path):
            readable.append(path)
        try:
            named = named_start(Path(path), start)
            refs = () if named else story
            ref, mine = _story_start(path, refs, named)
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
        if named:
            started.append(path)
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
        if refs and not mine and not dirty:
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
        started=started,
        unreadable=unreadable,
    )


@blueprint.node
def branch_folder(logger: logging.Logger, repo_dir: str = "") -> ReviewPaths:
    """The folder that holds the reviews of the branch the run started on, under the artifacts folder."""
    root = find_repo_root(repo_dir)
    project = Path(open_repo(root).common_dir).resolve().parent.name
    branch = active_branch(root) or short_sha(root)
    folder = str(artifacts_root().resolve() / "reviews" / project / branch / "spec")
    logger.info("the reviews of %s are kept in %s", branch, folder)
    return ReviewPaths(spec_dir=folder, name=branch.replace("/", "-"))


@blueprint.node
def written_decisions(logger: logging.Logger, story_id: str, repo_dir: str = "") -> list[str]:
    """The decision files of the service books whose `story:` line names this story."""
    if not story_id:
        return []
    root = find_book_root(repo_dir)
    pages = [p for p in sorted(root.glob("services/**/decisions/*.md")) if story_id in parse(str(p)).story.split()]
    logger.info("the story wrote %d decision(s)", len(pages))
    return [str(p) for p in pages]


__all__ = ["branch_folder", "resolve_review_target", "written_decisions"]
