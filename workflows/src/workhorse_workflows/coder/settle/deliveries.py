"""The deliveries of a workspace: each branch the coder recorded, with its pull request in every repository that holds it."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from workhorse_workflows.coder.settle.remote import PrView, read_repo
from workhorse_workflows.coder.run_branch.branch import is_artifacts_repo, repo_folders
from workhorse_workflows.coder.run_branch.record import Record, read_record, recorded_branches
from workhorse_workflows.kit.worktrees import has_branch


@dataclass
class Leg:
    """One delivery's branch in one repository."""

    folder: Path
    name: str
    record: Record | None
    pr: PrView


@dataclass
class Delivery:
    """One branch the coder pushed, and its legs; `error` is why a repository of it could not be read."""

    branch: str
    legs: list[Leg] = field(default_factory=list)
    error: str = ""

    @property
    def parent(self) -> str:
        """The parent branch any leg still records."""
        return next((leg.record.parent for leg in self.legs if leg.record and leg.record.parent), "")

    @property
    def runs(self) -> set[str]:
        """The run directories that cut this branch."""
        return {leg.record.run for leg in self.legs if leg.record and leg.record.run}

    def states(self) -> list[str]:
        """The pull request state in each repository that has one."""
        return [leg.pr.state for leg in self.legs if leg.pr.state != "none"]

    def leg(self, name: str) -> Leg | None:
        """The leg in the repository called *name*."""
        return next((leg for leg in self.legs if leg.name == name), None)


def code_folders(repo_dir: str, workspace: str) -> list[Path]:
    """The main folder of every code repository of the workspace."""
    return [folder for folder in repo_folders(repo_dir, workspace) if not is_artifacts_repo(folder)]


def collect(repo_dir: str, workspace: str) -> list[Delivery]:
    """Every delivery of the workspace, a parent before its children; a branch never pushed is left out."""
    folders = code_folders(repo_dir, workspace)
    held = {folder: [name for name in recorded_branches(folder) if has_branch(folder, name)] for folder in folders}
    reads = {folder: read_repo(folder, held[folder]) for folder in folders}
    found: list[Delivery] = []
    for branch in sorted({name for names in held.values() for name in names}):
        made = Delivery(branch)
        for folder in folders:
            if branch not in held[folder]:
                continue
            read = reads[folder]
            made.error = made.error or read.error
            made.legs.append(Leg(folder, folder.name, read_record(folder, branch), read.prs.get(branch, PrView())))
        if made.error or made.states():
            found.append(made)
    return ordered(found)


def ordered(found: list[Delivery]) -> list[Delivery]:
    """*found* with each parent ahead of its children."""
    by_branch = {item.branch: item for item in found}
    out: list[Delivery] = []
    seen: set[str] = set()

    def visit(item: Delivery) -> None:
        if item.branch in seen:
            return
        seen.add(item.branch)
        parent = by_branch.get(item.parent)
        if parent is not None:
            visit(parent)
        out.append(item)

    for item in found:
        visit(item)
    return out


__all__ = ["Delivery", "Leg", "code_folders", "collect", "ordered"]
