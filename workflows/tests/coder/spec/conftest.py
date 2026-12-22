"""The epic, the story and the service books a `spec` run reads."""
from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.worklist import WorkItem
from workhorse_workflows.coder.work_item import Work
from coder.book_story import EPIC_MD, STORY_MD
from _epics import epics_root
import _epics

STORY = "STORY-1"
EPIC = "EPIC-1"


def spec_dir() -> Path:
    """The story's spec folder under this test's artifacts dir."""
    return _epics.spec_dir(STORY)

STORY_REL = f"{EPIC}/stories/{STORY}"


def work(note: str = "") -> Work:
    return Work(item=WorkItem(id=STORY, kind="story", payload={"epic": EPIC}), note=note)

def _plan_context(repo_name: str) -> dict[str, Any]:
    """The plan the dev run left behind, naming the one repo the story touched."""
    return {
        "story": STORY,
        "services": [
            {"repo": repo_name, "path": ".", "type": "go", "plan_file": "plan-api.md"}
        ],
    }


@pytest.fixture
def docs(repo: Path, write: Callable[[Path, str], Path]) -> Path:
    """A docs repo ostler can load: one epic, one authored story, one spec dir."""
    write(epics_root() / EPIC / "epic.md", EPIC_MD)
    write(epics_root() / STORY_REL / "story.md", STORY_MD)
    write(repo / spec_dir() / "plan-context.json", json.dumps(_plan_context("api"), indent=2))
    return repo


@pytest.fixture
def alongside(
    tmp_path: Path,
    docs: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    name_workspace: Callable[[dict[str, Path]], None],
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """The docs repo *is* the code repo — the single-worktree shape, i.e."""
    (docs / spec_dir() / "plan-context.json").write_text(
        json.dumps(_plan_context("acme"), indent=2), encoding="utf-8"
    )
    name_workspace({"acme": docs})
    shutil.copytree(epics_root(), docs / "epics")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(docs))
    git(docs, "add", "epics")
    git(docs, "commit", "-q", "--allow-empty", "-m", f"feat: seed\n\nStory: {STORY}")
    return docs


def served_by(root: Path, write: Callable[[Path, str], Path], *services: str, covered: tuple[str, ...], under: str = "services") -> None:
    """Name the story's services, and give each covered one an executable book."""
    write(
        epics_root() / STORY_REL / "story.md",
        STORY_MD.replace("type: story\n", f"type: story\nservices: [{', '.join(services)}]\n"),
    )
    for name in covered:
        write(root / under / name / "service.py", "SERVICE = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "the story and its books"], cwd=root, check=True)
