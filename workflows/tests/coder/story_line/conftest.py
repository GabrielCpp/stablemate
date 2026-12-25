"""Fixtures of the story line's tests."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from _epics import epics_root
from _milestones import write_launch_milestone


from coder.dev.conftest import copies
from coder.story_line.stubs import EPIC, STORY_MD, _booked_epic, story_id

__all__ = ["copies"]


@pytest.fixture(autouse=True)
def _ambient_github_token_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A token in the developer's shell, which `resolve_github_token` must never pick up."""
    monkeypatch.setenv("GH_TOKEN", "ambient-token")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")


@pytest.fixture
def epic(
    repo: Path,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> Callable[..., Path]:
    """An epic of N stories that a milestone lists, committed — so the tree starts clean."""

    def _epic(count: int = 1, status: str = "Not started", services: str = "") -> Path:
        slugs = [f"STORY-{n}" for n in range(1, count + 1)]
        stories = "\n".join(f"### {slug}\n\n- title: Story {slug}\n- id: {story_id(slug)}\n" for slug in slugs)
        write(
            epics_root() / EPIC / "epic.md",
            f"---\nid: {EPIC}\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n{stories}",
        )
        for slug in slugs:
            write(
                epics_root() / EPIC / "stories" / slug / "story.md",
                STORY_MD.format(id=story_id(slug), title=f"Story {slug}", status=status, services=services),
            )
        write_launch_milestone(repo, EPIC)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Plan one epic", "--allow-empty")
        return repo

    return _epic


@pytest.fixture
def booked(
    epic: Callable[..., Path],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> Path:
    """The repo of an epic of one story whose service has an executable book."""
    return _booked_epic(epic, write, git)


@pytest.fixture
def workspace(
    tmp_path: Path,
    repo: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    name_workspace: Callable[[dict[str, Path]], None],
) -> Path:
    """A named workspace listing one code repo, for the drain's `resolve_impl_context`."""
    root = tmp_path / "ws"
    api = root / "api"
    api.mkdir(parents=True)
    git(api, "init", "-q", "-b", "main")
    write(api / "README.md", "# api\n")
    git(api, "add", "-A")
    git(api, "commit", "-qm", "Initial commit")
    name_workspace({"api": api})
    return root
