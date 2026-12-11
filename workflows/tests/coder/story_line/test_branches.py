"""The branches a coder run cuts and the commits it leaves on them."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.shared import delivery
from workhorse_workflows.coder.story_line import ship as pr
from workhorse_workflows.coder.shared.branches import open_story
from workhorse_workflows.coder.shared.story_commit import (
    commit_leftovers,
    stamp_story_passed,
)
from workhorse_workflows.coder.story_line import Coder
from _epics import epics_root
from _milestones import milestone_folder, write_launch_milestone
from coder.story_line.stubs import EPIC, GAVE_UP, MILESTONE, RUN_BRANCH, STORY_MD, _Agent, _Sub, _checkout_state, _dirty, _head, _on, _output, _subjects


def test_an_all_run_works_every_story_on_the_one_run_branch_and_opens_no_pr_offline(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every story of an all run is built on `coder/NAME`, and the checkout stays where it was."""
    repo = epic(count=2)
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert len(sub.calls_to("Dev")) == 2, sub.calls
    assert _output(run_env, open_story) == {
        "base_branch": "main",
        "story_branch": RUN_BRANCH,
        "worktree": _output(run_env, open_story)["worktree"],
        "held": "", "parked": "",
    }
    assert _head(repo) == "main"
    assert result.status == "skipped", result
    assert "FixCi" not in sub.calls, sub.calls


def _run_branches(repo: Path) -> list[str]:
    return subprocess.run(
        ["git", "branch", "--format=%(refname:short)", "--list", "story/*", "epic/*", "run/*"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.split()


@pytest.mark.parametrize(
    ("mode", "launched", "story", "branch"),
    [("epic", EPIC, "", f"epic/{EPIC}"), ("story", "", "STORY-1", "story/STORY-1"), ("all", "", "", RUN_BRANCH)],
)
def test_a_run_cuts_one_branch_named_for_its_mode(
    mode: Literal["all", "epic", "story"], launched: str, story: str,
    branch: str,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A story run cuts `story/ID`, an epic run `epic/ID`, an all run `run/NAME`, and nothing else, leaving the checkout alone."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(mode=mode, epic=launched, story=story), env(), _Agent())

    assert _head(repo) == "main"
    assert _run_branches(repo) == [branch]
    assert sub.calls == ["Spec", "Dev", "Review", "ScenarioQa"], sub.calls


def test_the_cut_leaves_its_record_in_the_repository(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    _Sub(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(mode="story", story="STORY-1"), run_env, _Agent())

    assert delivery.read_record(repo, "story/STORY-1") == delivery.Record(
        parent="",
        fork=subprocess.run(
            ["git", "rev-parse", "main"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip(),
        run=str(run_env.writer.run_dir),
    )


def test_a_finished_epic_leaves_the_milestones_as_they_were(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run tracks what it finished on its own worklist, so no shared list changes and the tree stays clean."""
    repo = epic()
    _Sub(repo).install(monkeypatch)
    before = (milestone_folder(repo, MILESTONE) / "milestone.md").read_text(encoding="utf-8")

    drive_flow(Coder(), env(), _Agent())

    assert (milestone_folder(repo, MILESTONE) / "milestone.md").read_text(encoding="utf-8") == before
    assert not [s for s in _subjects(repo) if "prune" in s], _subjects(repo)
    assert _dirty(repo) == "", _dirty(repo)


def test_an_opened_pr_goes_to_the_ship_lane_for_ci_and_stays_open(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ship lane gets CI green on the epic branch, and with no base it merges nothing."""
    repo = epic()
    subprocess.run(["git", "remote", "add", "origin", "https://example.com/acme.git"], cwd=repo, check=True)
    sub = _Sub(repo).install(monkeypatch)
    opened: list[tuple[str, str, str, str]] = []

    def _push_and_pr(
        logger: Any, path: Path, branch: str, base: str, title: str, body: str, token: str
    ) -> tuple[str, str]:
        opened.append((branch, base, title, body))
        return "opened", f"https://example.com/{path.name}/pull/1"

    monkeypatch.setattr(pr, "resolve_github_token", lambda path: "token")
    monkeypatch.setattr(pr, "_push_and_pr", _push_and_pr)

    result = drive_flow(Coder(mode="epic", epic=EPIC, operator_mode="human"), env(), _Agent())

    [(branch, base, title, body)] = opened
    assert (branch, base, title) == ("epic/EPIC-1", "main", "feat(acme): epic One")
    assert "- `STORY-1`" in body, body
    (lane,) = sub.calls_to("FixCi")
    assert (lane.branch, lane.base, lane.operator_mode) == ("epic/EPIC-1", "", "human")
    assert result.status == "passed", result


def test_a_run_over_two_epics_opens_and_ships_one_pr(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An all run delivers one branch: one PR for every story of every epic, and one ship lane."""
    repo = epic()
    write(
        epics_root() / "EPIC-2" / "epic.md",
        "---\nid: EPIC-2\ntitle: Epic Two\nstatus: active\n---\n\n# Epic Two\n\n## Stories\n\n### STORY-2\n\n- title: Story STORY-2\n",
    )
    write(
        epics_root() / "EPIC-2" / "stories" / "STORY-2" / "story.md",
        STORY_MD.format(slug="STORY-2", title="Story STORY-2", status="Not started", services=""),
    )
    write_launch_milestone(repo, EPIC, "EPIC-2")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Plan a second epic", "--allow-empty")
    git(repo, "remote", "add", "origin", "https://example.com/acme.git")
    sub = _Sub(repo).install(monkeypatch)
    opened: list[tuple[str, str, str, str]] = []

    def _push_and_pr(
        logger: Any, path: Path, branch: str, base: str, title: str, body: str, token: str
    ) -> tuple[str, str]:
        opened.append((branch, base, title, body))
        return "opened", f"https://example.com/{path.name}/pull/{len(opened)}"

    monkeypatch.setattr(pr, "resolve_github_token", lambda path: "token")
    monkeypatch.setattr(pr, "_push_and_pr", _push_and_pr)

    drive_flow(Coder(operator_mode="human"), env(), _Agent())

    assert [item[0] for item in opened] == [RUN_BRANCH], opened
    assert opened[0][2] == "feat(acme): coder run t", opened[0][2]
    assert "- `STORY-1`" in opened[0][3] and "- `STORY-2`" in opened[0][3], opened[0][3]
    assert [lane.branch for lane in sub.calls_to("FixCi")] == [RUN_BRANCH]


def test_the_epic_reaches_the_sub_flows_and_story_mode_passes_its_own(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_story_epic` — the *story's* epic, which in story mode is discovered by scanning."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(mode="story", story="STORY-1"), env(), _Agent())

    assert [c.work.item.payload["epic"] for c in sub.calls_to("Dev")] == [EPIC]
    assert [c.work.item.payload["epic"] for c in sub.calls_to("ScenarioQa")] == [EPIC]


def test_turn_minutes_reaches_every_lane(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(turn_minutes=7), env(), _Agent())

    assert {"Spec", "Dev", "ScenarioQa"} <= set(sub.calls), sub.calls
    assert {c.turn_minutes for c in sub.seen} == {7}, sub.seen


def test_the_operators_uncommitted_files_never_reach_a_story_worktree(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A story starts in a worktree cut from a commit, so no lane has anything already dirty to subtract."""
    repo = epic()
    orphan = repo / "src" / "abandoned.py"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text("def strand():\n    return 1\n", encoding="utf-8")
    before = _dirty(repo)
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(mode="story", story="STORY-1"), env(), _Agent())

    lanes = [*sub.calls_to("Spec"), *sub.calls_to("Dev"), *sub.calls_to("ScenarioQa")]
    assert lanes, sub.calls
    assert all(lane.preexisting == () for lane in lanes), [lane.preexisting for lane in lanes]
    assert not (_on(repo, "story/STORY-1") / "src" / "abandoned.py").exists()
    assert _dirty(repo) == before


def _branch_subjects(repo: Path, branch: str) -> list[str]:
    return subprocess.run(
        ["git", "log", "--format=%s", "--reverse", f"main..{branch}"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.splitlines()


def test_an_epic_run_leaves_one_commit_per_story_on_the_epic_branch(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each passed story folds into one commit, with no merge commit, before the next story starts."""
    repo = epic(count=2)
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(mode="epic", epic=EPIC), env(), _Agent())

    assert _branch_subjects(repo, f"epic/{EPIC}") == ["feat(acme): story STORY-1", "feat(acme): story STORY-2"]
    merges = subprocess.run(
        ["git", "log", "--merges", "--format=%s", f"epic/{EPIC}"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    assert merges == []
    assert not (repo / "src" / "STORY-1.py").exists()


def test_a_story_run_keeps_every_commit_the_story_made(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    _Sub(repo, leftover="notes/{story}.md").install(monkeypatch)

    drive_flow(Coder(mode="story", story="STORY-1"), env(), _Agent())

    assert len(_branch_subjects(repo, "story/STORY-1")) > 1, _branch_subjects(repo, "story/STORY-1")


def test_a_story_run_leaves_the_operator_checkout_on_its_branch(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The operator's HEAD, branch and uncommitted files are what they were before the run, byte for byte."""
    repo = epic(count=2)
    write(repo / "notes.txt", "mine\n")
    snapshot = _checkout_state(repo)
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert _checkout_state(repo) == snapshot


def test_re_verifying_given_up_stories_moves_each_status_to_passed(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The re-verification pass, which produces no diff at all and is still the loop's most valuable work."""
    repo = epic(count=4, status=GAVE_UP)
    sub = _Sub(repo, changes=False).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls.count("Dev") == 4, sub.calls
    for n in range(1, 5):
        story = epics_root() / EPIC / "stories" / f"STORY-{n}" / "story.md"
        assert "QA passed" in story.read_text(encoding="utf-8"), story


def test_the_storys_operator_context_stays_out_of_the_repository(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gate file in the epics root stays out of the repository, so it never reads as dirt to the next story's snapshot."""
    repo = epic(count=2)
    context = str(epics_root() / EPIC / "stories/{story}/context.md")
    sub = _Sub(repo, leftover=context).install(monkeypatch)

    result = drive_flow(Coder(), env(), _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("ScenarioQa")) == 2, sub.calls
    assert _dirty(repo) == "", _dirty(repo)
    assert Path(context.format(story="STORY-1")).is_file()


def test_a_leftover_qa_already_passed_over_commits_at_close(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dirty paths QA saw unchanged go straight to the leftovers commit: no reprove."""
    repo = epic()
    sub = _Sub(repo, leave_dirty=True).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("ScenarioQa")) == 1, sub.calls
    assert sub.calls == ["Spec", "Dev", "Review", "ScenarioQa"], sub.calls
    assert _output(run_env, commit_leftovers)["committed"] is True
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)


def test_a_leftover_that_is_only_the_storys_markdown_commits_at_close(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Story metadata proves nothing new: no second QA, no second dev turn."""
    repo = epic()
    notes = str(epics_root() / EPIC / "stories/{story}/notes.md")
    sub = _Sub(repo, leftover=notes).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("Dev")) == 1, sub.calls
    assert len(sub.calls_to("ScenarioQa")) == 1, sub.calls
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)
