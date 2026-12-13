"""What a run changed in the artifacts folder, and the commit that keeps it."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.author import blueprint
from workhorse_workflows.coder.role.turn_limit import SILENCE_S, owner_profile, turn_seconds
from workhorse_workflows.kit import commit_paths, open_repo
from workhorse_workflows.kit.paths import artifacts_root, ostler_for


@dry_run(paths=[])
class Dirty(BaseModel):
    """The paths of the artifacts folder that differ from its last commit."""

    paths: list[str] = Field(description="Each changed or new path, relative to the artifacts folder.")


@dry_run(path="")
class Folder(BaseModel):
    """One folder of the planning graph."""

    path: str = Field(description="The folder, relative to the artifacts folder.")


@dry_run(committed=False)
class Committed(BaseModel):
    """Whether a commit was made."""

    committed: bool = Field(description="False when the paths held no change.")


def _relative(path: Path) -> str:
    return path.resolve().relative_to(artifacts_root().resolve()).as_posix()


def outside(paths: list[str], before: list[str], folder: str) -> list[str]:
    """The paths that are new since `before` and sit outside `folder`."""
    return [p for p in paths if p not in before and p != folder and not p.startswith(f"{folder}/")]


def turn_settings(turn_minutes: int) -> dict[str, Any]:
    """The keywords every author turn is run with."""
    return {
        "power": "high",
        "timeout": turn_seconds(turn_minutes),
        "deadline": turn_seconds(turn_minutes),
        "silence": SILENCE_S,
        "profile": owner_profile("author"),
        "add_dirs": [str(artifacts_root())],
    }


@blueprint.node
def dirty_paths(logger: logging.Logger) -> Dirty:
    """List every changed or new path of the artifacts folder."""
    repo = open_repo(artifacts_root())
    found = set(repo.untracked_files)
    found.update(item.a_path for item in repo.index.diff(None) if item.a_path)
    if repo.head.is_valid():
        found.update(item.a_path for item in repo.index.diff("HEAD") if item.a_path)
    logger.info("%d path(s) differ from the last commit", len(found))
    return Dirty(paths=sorted(found))


@blueprint.node
def folder_of(logger: logging.Logger, epic: str = "", repo_dir: str = "") -> Folder:
    """Find the epics folder of the milestone, or the folder of one epic."""
    graph = ostler_for(repo_dir).reload().graph
    if not epic:
        return Folder(path=_relative(graph.doc_roots["epics"]))
    found = graph.epic_by_ref(epic)
    if found is None:
        raise WorkflowFailed(f"no epic '{epic}' on disk")
    return Folder(path=_relative(found.directory))


@blueprint.node
def commit_folders(logger: logging.Logger, message: str, folders: list[str]) -> Committed:
    """Commit the given folders and files of the artifacts folder."""
    done = commit_paths(artifacts_root(), message, *folders)
    logger.info("committed %s: %s", ", ".join(folders), done)
    return Committed(committed=done)


__all__ = ["Committed", "Dirty", "Folder", "commit_folders", "dirty_paths", "folder_of", "outside", "turn_settings"]
