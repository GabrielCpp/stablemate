"""What `kit.git`'s two committing helpers are allowed to stage."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pytest
from git.exc import GitError

from workhorse.testing import make_git_repo
from workhorse_workflows.kit.git import (
    commit_all,
    commit_paths,
    commit_returning_refusal,
    diff_to_commit,
    last_commit_subject,
    last_commit_trailer,
    trunk_base,
)


def _tracked(root: Path, ref: str = "HEAD") -> set[str]:
    """The paths touched by commit ``ref``."""
    out = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", ref],
        cwd=str(root),
        check=True,
        capture_output=True,
        text=True,
    )
    return {line for line in out.stdout.splitlines() if line}


def _head_subject(root: Path) -> str:
    out = subprocess.run(
        ["git", "log", "-1", "--format=%s"], cwd=str(root), check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


def _write(root: Path, rel: str, text: str = "x\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_commit_paths_stages_only_the_named_paths(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/epics/index.md")
    _write(root, "src/unrelated.py")

    assert commit_paths(root, "author: epic backlog authoring", "docs") is True
    assert _tracked(root) == {"docs/epics/index.md"}
    assert (root / "src/unrelated.py").exists()


def test_commit_paths_takes_a_deletion_an_agent_already_staged(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/gone.md")
    _write(root, "docs/kept.md")
    assert commit_paths(root, "docs: write both", "docs") is True
    subprocess.run(["git", "rm", "-q", "docs/gone.md"], cwd=str(root), check=True)
    _write(root, "docs/kept.md", "changed\n")
    _write(root, "docs/new.md", "a page of its own\n")

    assert commit_paths(root, "docs: retire one", "docs/gone.md", "docs/kept.md", "docs/new.md") is True
    assert _tracked(root) == {"docs/gone.md", "docs/kept.md", "docs/new.md"}
    assert not (root / "docs/gone.md").exists()
    listed = subprocess.run(["git", "ls-files", "docs"], cwd=str(root), check=True, capture_output=True, text=True)
    assert listed.stdout.split() == ["docs/kept.md", "docs/new.md"]


def test_commit_paths_takes_a_tracked_file_under_an_ignored_folder(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, ".gitignore", "epics/\n")
    _write(root, "epics/one/story.md", "status: started\n")
    subprocess.run(["git", "add", "-f", "--", ".gitignore", "epics/one/story.md"], cwd=str(root), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "track the story"], cwd=str(root), check=True)
    _write(root, "epics/one/story.md", "status: QA passed\n")

    assert commit_paths(root, "docs: mark it passed", "epics/one/story.md") is True
    assert _tracked(root) == {"epics/one/story.md"}


def _track_story_under_ignored_epics(root: Path) -> None:
    _write(root, ".gitignore", "epics/\n")
    _write(root, "epics/s/story.md", "status: started\n")
    subprocess.run(["git", "add", "-f", "--", ".gitignore", "epics/s/story.md"], cwd=str(root), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "track the story"], cwd=str(root), check=True)


def test_commit_paths_skips_an_untracked_ignored_sibling_of_a_tracked_file(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _track_story_under_ignored_epics(root)
    _write(root, "epics/s/story.md", "status: QA passed\n")
    _write(root, "epics/s/context.md", "notes\n")

    assert commit_paths(root, "docs: x", "epics/s/story.md", "epics/s/context.md", verify=False) is True
    assert _tracked(root) == {"epics/s/story.md"}
    assert (root / "epics/s/context.md").exists()
    assert _git(root, "ls-files", "epics/s/context.md") == ""
    assert _git(root, "diff", "--cached", "--name-only") == ""


def test_commit_paths_is_false_for_only_an_untracked_ignored_file(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _track_story_under_ignored_epics(root)
    _write(root, "epics/s/context.md", "notes\n")
    before = _git(root, "rev-parse", "HEAD")

    assert commit_paths(root, "docs: x", "epics/s/context.md", verify=False) is False
    assert _git(root, "rev-parse", "HEAD") == before


def test_commit_paths_with_no_pathspecs_commits_nothing(tmp_path: Path) -> None:
    """The regression this file exists for."""
    root = make_git_repo(tmp_path / "acme")
    _write(root, "src/unrelated.py")

    assert commit_paths(root, "should not land") is False
    assert _head_subject(root) == "init"
    assert _tracked(root) == {"README.md"}


def test_commit_paths_is_false_when_the_scope_did_not_change(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "src/unrelated.py")

    assert commit_paths(root, "author: nothing to say", "docs") is False
    assert _head_subject(root) == "init"


def test_last_subject_names_the_last_commit_that_touched_the_path(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/a.md")
    assert commit_paths(root, "docs: write a", "docs") is True
    _write(root, "src/b.py")
    assert commit_paths(root, "feat: add b", "src") is True

    assert last_commit_subject(root, "docs") == "docs: write a"
    assert last_commit_subject(root, "missing") == ""


def test_last_trailer_reads_the_value_on_the_last_commit_that_touched_the_path(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/a.md")
    assert commit_paths(root, "docs: write a\n\nOkf-Book: repaired", "docs") is True
    _write(root, "src/b.py")
    assert commit_paths(root, "feat: add b", "src") is True

    assert last_commit_trailer(root, "Okf-Book", "docs") == "repaired"
    assert last_commit_trailer(root, "Okf-Book", "src") == ""


def test_diff_to_commit_shows_a_new_and_a_deleted_path_and_leaves_the_index_as_it_was(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/old.md")
    assert commit_paths(root, "docs: write old", "docs") is True
    (root / "docs/old.md").unlink()
    _write(root, "docs/new.md")
    _write(root, "src/unrelated.py")

    diff = diff_to_commit(root, "docs/old.md", "docs/new.md")

    assert "docs/old.md" in diff
    assert "docs/new.md" in diff
    assert "unrelated" not in diff
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root, check=False).returncode == 0
    assert commit_paths(root, "docs: replace old", "docs/old.md", "docs/new.md") is True
    assert _tracked(root) == {"docs/new.md"}
    assert diff_to_commit(root, "docs/new.md") == ""


def _reject_commits(root: Path) -> None:
    """Install a pre-commit hook that refuses every commit."""
    hook = root / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\necho refused by the repo hook >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def test_commit_paths_runs_the_repo_hooks_unless_told_not_to(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _reject_commits(root)
    _write(root, "docs/services/api/index.md")

    with pytest.raises(GitError):
        commit_paths(root, "docs: update the book", "docs")
    assert _head_subject(root) == "init"

    assert commit_paths(root, "docs: update the book", "docs", verify=False) is True
    assert _tracked(root) == {"docs/services/api/index.md"}


def test_commit_all_still_sweeps_the_whole_tree(tmp_path: Path) -> None:
    """The deliberate sweep survives — it is correct in a checkout the run owns."""
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/epics/index.md")
    _write(root, "src/unrelated.py")

    assert commit_all(root, "coder: STORY-1") is True
    assert _tracked(root) == {"docs/epics/index.md", "src/unrelated.py"}


def test_commit_all_is_false_on_a_clean_tree(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    assert commit_all(root, "nothing") is False
    assert _head_subject(root) == "init"


def test_commit_helpers_are_fail_soft_off_a_repo(tmp_path: Path) -> None:
    """A bad path returns False rather than raising into an unattended run."""
    not_a_repo = tmp_path / "nowhere"
    not_a_repo.mkdir()
    assert commit_paths(not_a_repo, "m", "docs") is False
    assert commit_all(not_a_repo, "m") is False


def test_a_refused_commit_raises_instead_of_reading_as_an_empty_one(tmp_path: Path) -> None:
    """The regression that killed a real run."""
    root = make_git_repo(tmp_path / "acme")
    _write(root, "src/feature.py")
    (root / ".git" / "index.lock").write_text("", encoding="utf-8")

    with pytest.raises(GitError):
        commit_all(root, "coder: STORY-1")
    with pytest.raises(GitError):
        commit_paths(root, "coder: STORY-1", "src")

    (root / ".git" / "index.lock").unlink()
    assert commit_all(root, "coder: STORY-1") is True


def test_a_commit_waits_for_another_git_process_to_release_the_index(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _write(root, "docs/page.md")
    lock = root / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")
    release = threading.Timer(0.3, lock.unlink)
    release.start()

    refusal = commit_returning_refusal(root, "docs: page", "docs")
    release.join()

    assert (refusal, _tracked(root)) == ("", {"docs/page.md"})


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True, text=True)
    return out.stdout.strip()


def test_trunk_base_is_the_nearest_trunk_a_branch_left(tmp_path: Path) -> None:
    """A remote trunk that lags the local one would hand the branch every unpushed trunk commit as its own work."""
    root = make_git_repo(tmp_path / "acme")
    _git(root, "branch", "-M", "main")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    _write(root, "trunk.txt")
    _git(root, "add", "trunk.txt")
    _git(root, "commit", "-qm", "unpushed trunk work")
    local = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-qb", "story")
    _write(root, "story.txt")
    _git(root, "add", "story.txt")
    _git(root, "commit", "-qm", "the story")

    assert trunk_base(root) == local


def test_trunk_base_uses_the_origin_default_branch_when_main_lags(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    _git(root, "branch", "-M", "main")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(root, "checkout", "-qb", "develop")
    _write(root, "develop.txt")
    _git(root, "add", "develop.txt")
    _git(root, "commit", "-qm", "develop trunk")
    develop = _git(root, "rev-parse", "HEAD")
    _git(root, "update-ref", "refs/remotes/origin/develop", develop)
    _git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
    _git(root, "checkout", "-qb", "story")
    _write(root, "story.txt")
    _git(root, "add", "story.txt")
    _git(root, "commit", "-qm", "the story")

    assert trunk_base(root) == develop

