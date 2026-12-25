"""A story's own review range: its first commit, and the repos that hold its work."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from workhorse_workflows.coder.review.nodes import resolve_review_target
from workhorse_workflows.coder.review.value import RepoRange

Git = Callable[..., subprocess.CompletedProcess[str]]
Write = Callable[[Path, str], Path]
Commit = Callable[[str, str], str]


@pytest.fixture
def commit(topic_repos: dict[str, Path], git: Git, write: Write) -> Commit:
    """Commit one new file of `api` under a story, and return the sha."""
    api = topic_repos["api"]

    def _commit(name: str, story: str) -> str:
        write(api / name, f"package {name}\n")
        git(api, "add", "-A")
        git(api, "commit", "-qm", f"feat(api): add {name}\n\nStory: {story}")
        return git(api, "rev-parse", "HEAD").stdout.strip()

    return _commit


@pytest.fixture
def ranges(ambient: dict[str, str]) -> Callable[[str], list[RepoRange]]:
    def _ranges(story: str) -> list[RepoRange]:
        where = {name: ambient[name] for name in ("repo_dir", "workspace") if name in ambient}
        return resolve_review_target(logging.getLogger("test"), story, **where).repos

    return _ranges


Ranges = Callable[[str], list[RepoRange]]


def test_a_story_is_read_from_its_own_first_commit_in_the_repos_that_hold_its_work(
    story: str, commit: Commit, ranges: Ranges
) -> None:
    before = commit("other", "OTHER-1")
    commit("mine", story)

    [found] = ranges(story)

    assert Path(found.path).name == "api", found
    assert found.base == before, found


def test_a_story_built_before_others_is_read_without_their_commits(story: str, commit: Commit, ranges: Ranges) -> None:
    first = commit("mine", story)
    commit("other", "OTHER-1")
    last = commit("again", story)

    [found] = ranges(story)

    assert found.commits == [first, last], found


def test_a_range_with_no_other_story_is_read_whole(
    topic_repos: dict[str, Path], story: str, commit: Commit, ranges: Ranges, git: Git
) -> None:
    commit("mine", story)
    git(topic_repos["api"], "commit", "-q", "--allow-empty", "-m", "chore(api): carry no story")

    [found] = ranges(story)

    assert found.commits == [], found


SKILL = "---\nname: demo\nmetadata:\n  generated_by: farrier\n---\n\nFollow the library.\n"
AGENT_CONFIG = "agents:\n  claude: true\nlocalInstructions:\n  - text: Aggregated.\n    paths: [.]\n"


def test_the_agent_files_farrier_wrote_are_named_as_not_the_change(
    topic_repos: dict[str, Path], story: str, commit: Commit, ranges: Ranges, write: Write
) -> None:
    api = topic_repos["api"]
    write(api / "agents.yml", AGENT_CONFIG)
    write(api / "docs/AGENTS.md", "Written by hand.\n")
    write(api / "AGENTS.md", "Aggregated from the library.\n")
    write(api / ".agents/skills/demo/SKILL.md", SKILL)
    write(api / ".agents/skills/demo/rules/lint.yml", "id: demo\n")
    (api / ".claude/skills").mkdir(parents=True)
    (api / ".claude/skills/demo").symlink_to("../../.agents/skills/demo")
    commit("mine", story)

    [found] = ranges(story)

    assert found.generated == [
        ".agents/skills/demo/SKILL.md",
        ".agents/skills/demo/rules/lint.yml",
        ".claude/skills/demo",
        "AGENTS.md",
    ]


def test_a_repo_that_changed_only_agent_files_is_not_reviewed(
    topic_repos: dict[str, Path], story: str, ranges: Ranges, git: Git, write: Write
) -> None:
    api = topic_repos["api"]
    write(api / ".agents/skills/demo/SKILL.md", SKILL)
    git(api, "add", "-A")
    git(api, "commit", "-qm", f"chore(api): refresh the agent files\n\nStory: {story}")

    assert ranges(story) == []
