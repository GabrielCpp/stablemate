"""End-to-end tests for `coder`'s main graph — the epic/story loop itself."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.kit.qa import runner as qa_runner
from workhorse_workflows.coder.story_line.spec import record_spec_book_paths
from workhorse_workflows.coder.shared.branches import open_story
from workhorse_workflows.coder.shared import work
from workhorse_workflows.coder.shared.queue import begin_run, resolve_launch
from workhorse_workflows.coder.shared.story_commit import (
    check_repos_clean,
    stamp_story_passed,
)
from workhorse_workflows.coder.story_line import Coder
from _epics import epics_root
from _milestones import write_launch_milestone
from coder.story_line.stubs import EPIC, RUN_BRANCH, STORY_MD, _Agent, _booked_epic, _StubFlow, _Sub, _dirty, _on, _output, _subjects




def test_one_epic_of_one_story_builds_it_and_ends_when_the_worklist_is_done(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The whole loop in one pass: milestone → story → commit → no PR offline."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls == ["Docs", "Dev", "Review", "Qa"], sub.calls
    assert _output(run_env, check_repos_clean)["clean"] is True
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)
    assert (_on(repo, RUN_BRANCH) / "src" / "STORY-1.py").is_file()
    assert not (repo / "src" / "STORY-1.py").exists()
    assert _output(run_env, resolve_launch)["mode"] == "epic"


def test_a_coder_run_never_brings_down_the_shared_copy(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    _Sub(repo).install(monkeypatch)
    run_env = env()
    shared_down: list[str] = []
    released: list[str] = []
    monkeypatch.setattr(qa_runner, "teardown_stack", lambda *_a, **_k: shared_down.append("shared"), raising=False)
    monkeypatch.setattr(qa_runner, "release_copy", lambda _log, **kw: released.append(kw["lease"]))

    drive_flow(Coder(), run_env, _Agent())

    assert shared_down == []
    assert released == [qa_runner.copy_lease(run_env.writer.run_id)], released


@pytest.mark.parametrize("booked", [False, True])
def test_every_coder_lane_plays_on_the_run_copy(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    booked: bool,
) -> None:
    repo = _booked_epic(epic, write, git) if booked else epic()
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    lease = qa_runner.copy_lease(run_env.writer.run_id)
    judged = sub.book_seen if booked else sub.calls_to("Qa")
    assert len(judged) == 1, judged
    assert {lane.lease for lane in judged} == {lease}, [lane.lease for lane in judged]


def test_a_story_a_book_judges_never_enters_scenario_qa(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls == ["Docs", "Dev", "Review"], sub.calls
    assert sub.book_calls == ["BookQa"], sub.book_calls
    assert _output(run_env, stamp_story_passed)["stamped"] is True


def _second_epic(write: Callable[[Path, str], Path], name: str, slug: str) -> None:
    """Another epic of one story, beside the fixture's."""
    write(
        epics_root() / name / "epic.md",
        f"---\ntitle: {name}\nstatus: active\n---\n\n# {name}\n\n## Stories\n\n### {slug}\n\n- title: Story {slug}\n",
    )
    write(
        epics_root() / name / "stories" / slug / "story.md",
        STORY_MD.format(slug=slug, title=f"Story {slug}", status="Not started", services=""),
    )


def test_a_launch_over_every_epic_files_what_the_milestones_list_in_their_order(
    epic: Callable[..., Path], write: Callable[[Path, str], Path]
) -> None:
    """An epic no milestone lists stays out of the run, whatever else sits on the shelf."""
    repo = epic()
    _second_epic(write, "EPIC-2", "OTHER-1")
    _second_epic(write, "EPIC-3", "LOOSE-1")
    write_launch_milestone(repo, "EPIC-2", EPIC)

    launch = resolve_launch(logging.getLogger("test"), repo_dir=str(repo))

    assert [(e.epic, e.slug) for e in launch.entries] == [("EPIC-2", "OTHER-1"), (EPIC, "STORY-1")]


def test_a_launch_over_every_epic_skips_a_supersededwrite_launch_milestone(
    epic: Callable[..., Path], write: Callable[[Path, str], Path]
) -> None:
    repo = epic()
    _second_epic(write, "EPIC-2", "OTHER-1")
    write_launch_milestone(repo, "EPIC-2", status="superseded", name="0002-dropped")

    launch = resolve_launch(logging.getLogger("test"), repo_dir=str(repo))

    assert [e.epic for e in launch.entries] == [EPIC]


@pytest.mark.parametrize(
    ("listed", "refusal"),
    [((), "no milestone in the book"), (("EPIC-9",), "does not hold: EPIC-9")],
)
def test_a_launch_over_every_epic_refuses_a_milestone_list_it_cannot_run(
    listed: tuple[str, ...], refusal: str, epic: Callable[..., Path]
) -> None:
    repo = epic()
    write_launch_milestone(repo, *listed)

    with pytest.raises(WorkflowFailed, match=refusal):
        resolve_launch(logging.getLogger("test"), repo_dir=str(repo))


def test_the_spec_passs_book_file_is_committed_before_dev_starts(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workflow commits the spec pass's book delta, so dev's clean-repo check never counts the spec as dev's leftovers."""
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo, spec_page="services/app/journeys/x.py").install(monkeypatch)
    run_env = env()

    drive_flow(Coder(mode="story", story="STORY-1"), run_env, _Agent())

    assert sub.dirty_at_dev == [], sub.dirty_at_dev
    assert "docs(acme): specify STORY-1 in the book" in _subjects(repo), _subjects(repo)
    assert _output(run_env, record_spec_book_paths)["book_paths"] == ["services/app/journeys/x.py"]
    assert _dirty(repo) == "", _dirty(repo)


def test_a_story_naming_no_service_reaches_dev_and_scenario_qa_with_no_spec_commit(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo, docs_status="not_applicable").install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls == ["Docs", "Dev", "Review", "Qa"], sub.calls
    assert sub.book_calls == [], sub.book_calls
    assert not any("in the book" in subject for subject in _subjects(repo)), _subjects(repo)
    assert not (run_env.writer.run_dir / record_spec_book_paths.__name__).exists()


def test_the_dev_owner_is_handed_its_work_item_and_the_branch_it_lands_on(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The graph names no conversation: the dev owner keys its own session off the work item."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(mode="story", story="STORY-1"), run_env, _Agent())

    [dev] = sub.calls_to("Dev")
    assert dev.work.item.id == "STORY-1"
    assert _output(run_env, open_story)["story_branch"] == "story/STORY-1"
    assert dev.repo_dir == _output(run_env, open_story)["worktree"]
    assert "session_id" not in _StubFlow.model_fields


def test_the_story_commits_as_a_conventional_commit_and_its_status_stamp_does_not(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The subjects the coder writes into somebody else's repo are release inputs."""
    repo = epic()
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    subjects = _subjects(repo)
    story = next(s for s in subjects if s.startswith("feat("))
    assert story == "feat(acme): story STORY-1", story
    assert not any("QA passed" in s for s in subjects), subjects
    bodies = subprocess.run(
        ["git", "log", "--all", "--format=%b"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout
    assert f"Epic: {EPIC}" not in bodies, bodies
    assert "Story: STORY-1" in bodies, bodies


def test_a_fresh_run_drops_the_worklist_and_answers_a_previous_run_left_in_the_run_dir(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A run dir outlives the run that made it, and its worklist and answer log must not."""
    repo = epic()
    _Sub(repo).install(monkeypatch)
    run_env = env()
    run_env.writer.run_dir.mkdir(parents=True, exist_ok=True)
    (run_env.writer.run_dir / work.WORKLIST_FILE).write_text(
        '{"items": [{"id": "STORY-1", "kind": "story", "status": "done"}]}\n',
        encoding="utf-8",
    )
    (run_env.writer.run_dir / work.ANSWER_LOG).write_text(
        "## STORY-1\n\nA stale answer.\n\n", encoding="utf-8"
    )

    result = drive_flow(Coder(), run_env, _Agent())

    assert _output(run_env, begin_run)["cleared"] == [work.WORKLIST_FILE, work.ANSWER_LOG]
    assert (_on(repo, RUN_BRANCH) / "src" / "STORY-1.py").is_file()
    assert not (run_env.writer.run_dir / work.ANSWER_LOG).exists()
    assert result.status == "skipped", result


def test_the_story_is_stamped_and_the_next_selection_reads_it_as_done(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What actually terminates the story loop: the status the commit stamps."""
    repo = epic()
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    story = (epics_root() / EPIC / "stories" / "STORY-1" / "story.md").read_text(
        encoding="utf-8"
    )
    assert "status: QA passed" in story, story
    assert "- **Status**: QA passed" in story, story
