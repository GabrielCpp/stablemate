"""The reviewers each agent CLI can offer, best first."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Reviewer:
    """One way to obtain candidate findings on a change from a fresh session of one CLI."""

    name: str
    kind: Literal["skill", "brief"]
    skill: str = ""
    arguments: str = ""
    remedy: str = ""


BRIEF = Reviewer(name="stablemate-brief", kind="brief")

RANKING: dict[str, tuple[Reviewer, ...]] = {
    "claude": (
        Reviewer(
            name="claude-code-review",
            kind="skill",
            skill="code-review",
            arguments="{depth}",
            remedy="update Claude Code to a version that bundles the code-review skill",
        ),
        BRIEF,
    ),
}


def ranked(cli: str) -> tuple[Reviewer, ...]:
    """The reviewers `cli` can run, best first. The brief is the last rank everywhere."""
    return RANKING.get(cli, (BRIEF,))


def named(cli: str, name: str) -> Reviewer | None:
    """The reviewer of `cli` called `name`, or None when `cli` offers no such reviewer."""
    return next((r for r in ranked(cli) if r.name == name), None)


__all__ = ["BRIEF", "RANKING", "Reviewer", "named", "ranked"]
