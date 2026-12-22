"""Taking a coder run's work: it leaves a branch for review, and a round has no reviewer to merge it."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from paddock.tasks.stablemate import TrialError, git
from workhorse_workflows.coder.run_branch.record import read_record, recorded_branches


def delivered_branches(repo: Path, run_name: str) -> list[str]:
    """The branches of *repo* the coder run *run_name* recorded as its own."""
    return [
        branch
        for branch in recorded_branches(repo)
        if (kept := read_record(repo, branch)) is not None and Path(kept.run).name == run_name
    ]


def take_delivery(repos: Iterable[Path], run_name: str, *, finished: bool) -> list[Path]:
    """Merge what the coder run *run_name* committed into the checkout of each repo it worked in."""
    taken: list[Path] = []
    for repo in repos:
        branches = delivered_branches(repo, run_name)
        for branch in branches:
            git("merge", "--quiet", "--no-edit", branch, cwd=repo)
        if branches:
            taken.append(repo)
    if finished and not taken:
        raise TrialError(f"the coder run {run_name} finished and no staged repo records a branch of it")
    return taken
