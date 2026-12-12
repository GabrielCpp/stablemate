"""The planned epic the story branch tests open."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from _epics import epics_root
from _stacked import Hub

from workhorse_workflows.coder.run_branch import base_branch as stacking

EPIC = "EPIC-1"
STORY = "STORY-1"
SECOND = "STORY-2"


def _story(story: str, title: str, needs: str) -> str:
    return f"---\nid: {story}\ntype: story\n---\n\n# {title}\n\n## Dependencies\n\n{needs}\n"


@pytest.fixture
def planned(repo: Path, write: Callable[[Path, str], Path]) -> Path:
    """The repo, and an epic with two stories in the artifacts folder, the second needing the first."""
    write(
        epics_root() / EPIC / "epic.md",
        f"---\nid: {EPIC}\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n"
        f"### {STORY}\n\n- title: One\n\n### {SECOND}\n\n- title: Two\n",
    )
    write(epics_root() / EPIC / "stories" / STORY / "story.md", _story(STORY, "One", "(none)"))
    write(epics_root() / EPIC / "stories" / SECOND / "story.md", _story(SECOND, "Two", f"- Blocked by: {STORY}"))
    return repo


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> Hub:
    found = Hub()
    monkeypatch.setattr(stacking, "resolve_github_token", lambda _path: "token")
    monkeypatch.setattr(
        stacking,
        "resolve_repo",
        lambda path, token=None: (SimpleNamespace(name=Path(path).name), "o/r"),
    )
    monkeypatch.setattr(stacking, "find_open_pr", lambda gh, branch: found.prs.get((gh.name, branch)))
    return found
