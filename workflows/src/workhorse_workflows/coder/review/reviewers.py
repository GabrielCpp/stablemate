"""The reviewers each agent CLI can offer, best first."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Reviewer:
    """One way to obtain candidate findings on a change from a fresh session of one CLI."""

    name: str
    kind: Literal["skill", "agent", "command", "brief"]
    skill: str = ""
    agent: str = ""
    command: str = ""
    arguments: str = ""
    remedy: str = ""

    @property
    def shipped(self) -> bool:
        """True when the CLI ships this reviewer, so a session may find it missing."""
        return self.kind != "brief"


BRIEF = Reviewer(name="stablemate-brief", kind="brief")

RANKING: dict[str, tuple[Reviewer, ...]] = {
    "claude": (BRIEF,),
    "copilot": (
        Reviewer(
            name="copilot-code-review",
            kind="agent",
            agent="code-review",
            remedy="update the Copilot CLI to a version whose task tool starts the code-review agent",
        ),
        BRIEF,
    ),
}


UNCOUNTED: dict[str, tuple[Reviewer, ...]] = {
    "claude": (
        Reviewer(
            name="claude-code-review",
            kind="skill",
            skill="code-review",
            arguments="{depth}",
            remedy="update Claude Code to a version that bundles the code-review skill",
        ),
        Reviewer(
            name="claude-plugin-code-review",
            kind="skill",
            skill="code-review:code-review",
            remedy="install and enable the code-review plugin of the claude-plugins-official marketplace",
        ),
    ),
    "codex": (
        Reviewer(
            name="codex-review",
            kind="command",
            command="codex exec review --base <base>",
            remedy="update Codex to a version whose `codex exec` has the review subcommand",
        ),
    ),
    "opencode": (
        Reviewer(
            name="opencode-review",
            kind="command",
            command="opencode run --command review <base>",
            remedy="update OpenCode to a version that ships the review command",
        ),
    ),
}


def ranked(cli: str) -> tuple[Reviewer, ...]:
    """The reviewers a review of `cli` falls through, best first. The brief is the last rank everywhere."""
    return RANKING.get(cli, (BRIEF,))


def offered(cli: str) -> tuple[Reviewer, ...]:
    """Every reviewer `cli` can run: the ranked ones, then those no comparison has counted yet."""
    return (*ranked(cli), *UNCOUNTED.get(cli, ()))


def named(cli: str, name: str) -> Reviewer | None:
    """The reviewer of `cli` called `name`, or None when `cli` offers no such reviewer."""
    return next((r for r in offered(cli) if r.name == name), None)


__all__ = ["BRIEF", "RANKING", "UNCOUNTED", "Reviewer", "named", "offered", "ranked"]
