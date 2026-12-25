"""Which commits and files belong to a story."""
from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from git.exc import GitError
from ostler.book.sources import story_commits

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.dev.value import ChangedFiles
from workhorse_workflows.coder.run_branch.commit import after_setup
from workhorse_workflows.kit import head_sha, is_ancestor, open_repo, trunk_base


def _story_trailers(message: str) -> set[str]:
    return {
        line.removeprefix("Story:").strip()
        for line in message.splitlines()
        if line.startswith("Story:")
    }


def trunk_story_base(root: Path, base: str, refs: tuple[str, ...]) -> str:
    """On trunk itself, the parent of this story's earliest commit; on a stacked branch, past leading foreign stories."""
    repo = open_repo(root)
    if repo.git.rev_parse(base) != repo.git.rev_parse("HEAD"):
        if not refs:
            return base
        wanted = set(refs)
        current = base
        log = repo.git.log("--reverse", "--first-parent", "--format=%x1e%H%x00%B", f"{base}..HEAD")
        for record in log.split("\x1e")[1:]:
            sha, _, message = record.partition("\x00")
            trailers = _story_trailers(message)
            if trailers and not (trailers & wanted):
                current = sha.strip()
                continue
            break
        return current
    grep = [f"--grep={ref}" for ref in refs]
    log = repo.git.log("--reverse", "--fixed-strings", *grep, "--format=%x1e%P%x00%B", "HEAD")
    wanted = set(refs)
    for record in log.split("\x1e")[1:]:
        parents, _, message = record.partition("\x00")
        if _story_trailers(message) & wanted and parents.split():
            return parents.split()[0]
    return base


def rebased_story_base(root: Path, branch: str, story: str) -> str:
    """The parent of the story's first commit after the last commit of another story on `branch`, or nothing when the story has none there."""
    base = ""
    log = open_repo(root).git.log("--first-parent", "--format=%x1e%P%x00%B", branch)
    for record in log.split("\x1e")[1:]:
        parents, _, message = record.partition("\x00")
        trailers = _story_trailers(message)
        if trailers and story not in trailers:
            break
        if trailers and parents.split():
            base = parents.split()[0]
    return base


def named_start(root: Path, since: str) -> str:
    """The full sha of the commit a person named as the start, or empty when the branch of `root` does not contain it."""
    sha = head_sha(root, f"{since}^{{commit}}") if since else ""
    return sha if sha and is_ancestor(root, sha, "HEAD") else ""


def story_base(root: Path, refs: tuple[str, ...], since: str = "") -> str:
    """The commit a change is measured from in `root`: the one a person named, or where the story's own work starts, past the run's commit of the agent files."""
    return named_start(root, since) or after_setup(root, trunk_story_base(root, trunk_base(root), refs))


def without_other_stories(root: Path, base: str, refs: tuple[str, ...]) -> tuple[list[str], int]:
    """The commits since `base`, oldest first, that no other story claims, and how many the range holds."""
    log = open_repo(root).git.log("--reverse", "--no-merges", "--format=%x1e%H%x00%B", f"{base}..HEAD")
    wanted = set(refs)
    kept: list[str] = []
    records = log.split("\x1e")[1:]
    for record in records:
        sha, _, message = record.partition("\x00")
        trailers = _story_trailers(message)
        if not trailers or trailers & wanted:
            kept.append(sha.strip())
    return kept, len(records)


def _lines(root: Path, *args: str) -> list[str]:
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=True, timeout=30
        )
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"git {' '.join(args[:2])} failed in {root}: {exc.stderr.strip()}") from exc
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


@dataclass(frozen=True)
class StoryChange:
    base: str
    files: tuple[str, ...]
    story: str = ""
    commits: tuple[str, ...] = ()
    among: int = 0
    whole: bool = False

    @property
    def narrowed(self) -> bool:
        return bool(self.commits) and not self.whole

    @property
    def reading(self) -> str:
        if not self.commits:
            return f"the range since {self.base}, no commit carries 'Story: {self.story}'"
        if self.whole:
            return f"story {self.story}: {len(self.commits)} commit(s), the whole range since {self.base}"
        return f"story {self.story}: {len(self.commits)} commit(s) among {self.among} since {self.base}"


def story_change(root: Path, refs: tuple[str, ...]) -> StoryChange:
    """The files a story changed in `root`: its own commits and the uncommitted work, or the range from its base."""
    top = Path(_lines(root, "rev-parse", "--show-toplevel")[0])
    base = story_base(top, refs)
    commits = tuple(dict.fromkeys(c for ref in refs for c in story_commits(str(top), ref)))
    since = _lines(top, "rev-list", "--reverse", "--no-merges", f"{base}..HEAD")
    whole = bool(commits) and set(commits) == set(since)
    found: list[str] = []
    if commits and not whole:
        for commit in commits:
            found += _lines(
                top, "diff-tree", "--no-commit-id", "--no-renames", "-r", "--name-only", "--root", commit
            )
        found += _lines(top, "diff", "--name-only", "--no-renames", "HEAD")
    else:
        found += _lines(top, "diff", "--name-only", "--no-renames", base)
    found += _lines(top, "ls-files", "--others", "--exclude-standard")
    return StoryChange(
        base=base,
        files=tuple(dict.fromkeys(found)),
        story=refs[0] if refs else "",
        commits=commits,
        among=len(since),
        whole=whole,
    )


@blueprint.node
def changed_files(
    logger: logging.Logger, cwd: str = "", story_slug: str = "", story_id: str = ""
) -> ChangedFiles:
    """Which files this story has already written in one service checkout."""
    if not cwd or not Path(cwd).expanduser().is_dir():
        return ChangedFiles()
    refs = tuple(dict.fromkeys(r for r in (story_id, story_slug) if r))
    try:
        change = story_change(Path(cwd).expanduser(), refs)
    except (GitError, ValueError, OSError, subprocess.SubprocessError) as exc:
        logger.info("could not list changed files in %s: %s", cwd, exc)
        return ChangedFiles()
    return ChangedFiles(paths=sorted(set(change.files)))


__all__ = ["StoryChange", "changed_files", "named_start", "rebased_story_base", "story_base", "story_change", "trunk_story_base", "without_other_stories"]
