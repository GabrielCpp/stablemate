"""A finished branch joins its base: moved in every repository, then proved again when the move changed it."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _settled import Github
from _stacked import Git, _commit
from coder.join.conftest import BRANCH, Plays
from coder.settle.conftest import World
from workhorse.gates import apply_answer
from workhorse.pyflow import park as pyflow_park
from workhorse_workflows.coder.qa.value import BasePlay, BaseRed
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.record import PLAY, flag, read_record

PARENT = "story/P"
FIRST = "milestone/MS-0002"
RED = BaseRed(service="acme.api", journey="Follow a link", report="/r/report.md")


def _agent(tree: Path, git: Git, calls: list[dict[str, Any]], *, resolves: Callable[[], bool] = lambda: True) -> Any:
    def turn(node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append({"prompt": node.prompt, "cwd": node.cwd, **ctx.as_dict()})
        if resolves():
            (tree / "clash.txt").write_text("both\n", encoding="utf-8")
            git(tree, "add", "clash.txt")
            return "(scripted)", {"status": "fixed", "notes": ""}
        return "(scripted)", {"status": "blocked", "notes": "needs a product choice"}

    return turn


def _answering(seen: list[str], then: Callable[[], object] = lambda: None) -> Any:
    def operator(path: Path, **_kwargs: Any) -> None:
        seen.append(path.read_text(encoding="utf-8"))
        then()
        path.write_text(apply_answer(seen[-1], "keep both"), encoding="utf-8")

    return patch.object(pyflow_park, "wait_for_answer", operator)


def _clashing(world: World, git: Git) -> Path:
    tree = world.cut(BRANCH)["api"]
    _commit(git, tree, "clash.txt", "branch\n")
    world.trunk_moves("clash.txt", "main\n")
    return tree


def _owed(world: World) -> list[str]:
    return [name for name, repo in world.repos.items() if flag(repo, BRANCH, PLAY)]


def test_a_branch_already_on_its_base_goes_on_without_a_play(world: World, git: Git, plays: Plays, join: Any) -> None:
    trees = world.cut(BRANCH)
    tip = _commit(git, trees["api"], "own.py")

    assert join().reds == []

    assert world.tip("api", BRANCH) == tip
    assert plays.played == []


def test_a_second_milestone_moves_onto_the_first_ones_landing_and_is_played_whole(world: World, git: Git, plays: Plays, join: Any) -> None:
    trees = world.cut(BRANCH)
    _commit(git, trees["api"], "own.py")
    for tree in world.ship(FIRST).values():
        git(tree, "push", "-q", "origin", f"{FIRST}:main")
    world.merged(FIRST)

    assert join().reds == []

    landed = world.tip("api", "origin/main")
    assert git(trees["api"], "merge-base", landed, BRANCH).stdout.strip() == landed
    assert (trees["api"] / "own.py").is_file()
    assert len(plays.played) == 1, plays.played
    assert "story_slug" not in plays.played[0] and "story_id" not in plays.played[0], plays.played
    assert plays.released == 1
    assert _owed(world) == []


@pytest.mark.parametrize(("arrived", "plays_owed"), [("epics/sharing/stories/open-a-link/story.md", 0), ("services/acme/api.py", 1)])
def test_a_moved_book_branch_owes_a_play_unless_its_base_gained_only_planning(
    world: World, git: Git, plays: Plays, join: Any, arrived: str, plays_owed: int
) -> None:
    world.cut(BRANCH)
    book = world.book(BRANCH)
    _commit(git, book, "own.md")
    (world.top / arrived).parent.mkdir(parents=True)
    (world.top / arrived).write_text("planned\n", encoding="utf-8")
    git(world.top, "add", "-f", arrived)
    git(world.top, "commit", "-qm", "land elsewhere")
    git(world.top, "push", "-q", "origin", "HEAD")
    landed = git(world.top, "rev-parse", "HEAD").stdout.strip()

    assert join().reds == []

    assert git(book, "merge-base", landed, BRANCH).stdout.strip() == landed
    assert len(plays.played) == plays_owed, plays.played


def test_a_conflict_is_resolved_by_a_turn_in_the_branchs_checkout(world: World, git: Git, plays: Plays, join: Any) -> None:
    tree = _clashing(world, git)
    calls: list[dict[str, Any]] = []

    assert join(_agent(tree, git, calls)).reds == []

    assert [call["cwd"] for call in calls] == [str(tree)]
    assert calls[0]["prompt"].endswith("resolve-replay.md")
    assert not base_branch.rebase_open(tree)
    assert (tree / "clash.txt").read_text(encoding="utf-8") == "both\n"
    assert len(plays.played) == 1


def test_a_conflict_the_turns_leave_open_is_asked_and_the_answer_reaches_the_next_turn(world: World, git: Git, join: Any) -> None:
    tree = _clashing(world, git)
    calls: list[dict[str, Any]] = []
    seen: list[str] = []

    with _answering(seen):
        join(_agent(tree, git, calls, resolves=lambda: bool(seen)))

    assert len(seen) == 1, seen
    assert len(calls) == 4
    assert "keep both" in calls[3]["answer"]
    assert not base_branch.rebase_open(tree)


def test_a_red_journey_is_returned_and_the_branch_still_owes_its_play(world: World, git: Git, plays: Plays, join: Any) -> None:
    tree = world.cut(BRANCH)["api"]
    _commit(git, tree, "own.py")
    world.trunk_moves("other.py")
    plays.readings = [BasePlay(played=True, reds=[RED]), BasePlay(played=True)]

    assert join().reds == [RED]
    assert _owed(world) != []

    _commit(git, tree, "fix.py")
    assert join(name="again").reds == []
    assert len(plays.played) == 2
    assert _owed(world) == []


def test_a_play_that_gave_no_reading_is_asked_and_played_again(world: World, git: Git, plays: Plays, join: Any) -> None:
    _commit(git, world.cut(BRANCH)["api"], "own.py")
    world.trunk_moves("other.py")
    plays.readings = [BasePlay(played=True, stopped=["acme.api: run said exit 2"]), BasePlay(played=True)]
    seen: list[str] = []

    with _answering(seen):
        assert join().reds == []

    assert "acme.api: run said exit 2" in seen[0]
    assert len(plays.played) == 2
    assert _owed(world) == []


def test_a_stack_that_does_not_come_up_is_asked_and_tried_again(world: World, git: Git, plays: Plays, join: Any) -> None:
    _commit(git, world.cut(BRANCH)["api"], "own.py")
    world.trunk_moves("other.py")
    plays.ready = "no"
    seen: list[str] = []

    with _answering(seen, then=lambda: setattr(plays, "ready", "yes")):
        assert join().reds == []

    assert "`serve`" in seen[0]
    assert len(plays.played) == 1


def test_a_moved_branch_no_book_covers_owes_nothing_more(world: World, git: Git, plays: Plays, join: Any) -> None:
    _commit(git, world.cut(BRANCH)["api"], "own.py")
    world.trunk_moves("other.py")
    plays.services = []

    assert join().reds == []

    assert plays.played == []
    assert _owed(world) == []


def test_a_replay_an_earlier_run_left_open_is_gone_on_with(world: World, git: Git, plays: Plays, join: Any) -> None:
    tree = _clashing(world, git)

    def dies(*args: Any, **kwargs: Any) -> Any:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        join(dies)
    assert base_branch.rebase_open(tree)
    (tree / "clash.txt").write_text("both\n", encoding="utf-8")

    calls: list[dict[str, Any]] = []
    assert join(_agent(tree, git, calls), name="again").reds == []

    assert calls == []
    assert not base_branch.rebase_open(tree)
    assert len(plays.played) == 1


def test_a_rebase_the_coder_did_not_start_is_asked_about_and_left_alone(world: World, git: Git, join: Any) -> None:
    tree = _clashing(world, git)
    git(tree, "fetch", "-q", "origin")
    with pytest.raises(subprocess.CalledProcessError):
        git(tree, "rebase", "origin/main")
    seen: list[str] = []

    with _answering(seen, then=lambda: git(tree, "rebase", "--abort")):
        calls: list[dict[str, Any]] = []
        join(_agent(tree, git, calls))

    assert "a rebase the coder did not start is open" in seen[0]


def test_a_branch_whose_parent_merged_moves_onto_trunk(world: World, git: Git, plays: Plays, join: Any) -> None:
    world.ship(PARENT)
    tree = world.cut(BRANCH, PARENT)["api"]
    _commit(git, tree, "own.py")
    world.merged(PARENT)

    join()

    landed = world.tip("api", "origin/main")
    assert git(tree, "rev-list", "--count", f"{landed}..{BRANCH}").stdout.strip() == "1"
    record = read_record(world.stack.api, BRANCH)
    assert record is not None and (record.parent, record.fork) == ("", landed)
    assert len(plays.played) == 1


def test_a_branch_follows_the_new_head_of_its_open_parent(world: World, git: Git, github: Github, plays: Plays, join: Any) -> None:
    parent = world.ship(PARENT)["api"]
    tree = world.cut(BRANCH, PARENT)["api"]
    _commit(git, tree, "own.py")
    fixed = _commit(git, parent, "review-fix.py")
    git(parent, "push", "-q", "origin", PARENT)
    world.sync(PARENT)

    join()

    assert git(tree, "rev-list", "--count", f"{fixed}..{BRANCH}").stdout.strip() == "1"
    record = read_record(world.stack.api, BRANCH)
    assert record is not None and (record.parent, record.fork) == (PARENT, fixed)
    assert len(plays.played) == 1
