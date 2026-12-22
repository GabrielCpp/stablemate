from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _epics import spec_dir
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv
from workhorse.worklist import WorkItem

from coder.review.scripted import (
    READ,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    cut,
    failure,
    mark,
    read,
    report_json,
    unavailable,
    verified,
)
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.review.value import Verdict
from workhorse_workflows.coder.work_item import DEFECT, STORY, Work

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., subprocess.CompletedProcess]
Write = Callable[[Path, str], Path]


def story_work(story: str, problems: tuple[str, ...] = ()) -> Work:
    item = WorkItem(id=story, kind=STORY, status="active", payload={"story_id": story})
    return Work(item=item, problems=list(problems))


def commit(git: Git, write: Write, root: Path, name: str, story: str) -> str:
    write(root / name, f"package {name}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"feat(api): add {name}\n\nStory: {story}")
    return git(root, "rev-parse", "HEAD").stdout.strip()


@pytest.fixture
def built(workspace: dict[str, Path], story: str, git: Git, write: Write) -> str:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    return story


def test_nothing_unread_is_clean_without_a_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git
) -> None:
    git(workspace["api"], "reset", "-q", "--hard", "main")
    agent = ScriptedAgent({})

    report = drive_as(Review(work=story_work(story)), env(), agent)

    assert report.status == "clean", report
    assert agent.calls == []


def test_confirmed_candidate_is_a_defect_item_naming_the_work(
    built: str, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})
    work = story_work(built)
    run_env = env()

    report = drive_as(Review(work=work), run_env, agent)

    assert report.status == "findings", report
    [defect] = report.defects
    assert defect.kind == DEFECT
    assert defect.payload["item"] == work.item.id
    assert "api/main.go:3" in defect.payload["summary"], defect
    assert report_json(run_env.writer.run_dir)["status"] == "findings"


@pytest.mark.parametrize(("outcome", "closed", "still_open"), [("closed", True, False), ("open", False, True)])
def test_answered_defect_is_closed_or_still_open(
    built: str, env: Env, drive_as: Drive, outcome: str, closed: bool, still_open: bool
) -> None:
    problem = f"{built}/defect-1: the loop never ends"
    agent = ScriptedAgent({READ: [read()], VERIFY: [verified(marks=[mark(f"{built}/defect-1", outcome)])]})

    report = drive_as(Review(work=story_work(built, (problem,))), env(), agent)

    assert (report.closed == [f"{built}/defect-1"]) is closed, report
    assert (report.still_open == [f"{built}/defect-1"]) is still_open, report
    assert report.status == ("findings" if still_open else "clean"), report


def test_second_review_after_record_is_clean(built: str, env: Env, drive_as: Drive) -> None:
    first = ScriptedAgent({READ: [read()]})
    drive_as(Review(work=story_work(built)), env(), first)
    second = ScriptedAgent({})

    report = drive_as(Review(work=story_work(built)), env(), second)

    assert report.status == "clean", report
    assert second.calls == []


def test_a_repo_first_changed_after_the_first_review_is_read_on_the_second(
    built: str, workspace: dict[str, Path], env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    first = ScriptedAgent({READ: [read()]})
    drive_as(Review(work=story_work(built)), env(), first)
    commit(git, write, workspace["web"], "later", built)
    second = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(work=story_work(built)), env(), second)

    assert report.status == "clean", report
    assert second.calls == [READ]
    assert str(workspace["web"]) in str(second.args[0])


def test_unavailable_reader_is_unread(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [unavailable()]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "unread", report
    assert "unavailable" in report.summary, report


def test_a_read_that_fails_is_unread_and_records_nothing(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [cut()]})
    second = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(work=story_work(built)), env(), agent)
    again = drive_as(Review(work=story_work(built)), env(), second)

    assert report.status == "unread", report
    assert again.status == "clean", again
    assert second.calls == [READ]


def test_a_verify_that_fails_twice_is_unread(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [failure(), failure()]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "unread", report
    assert agent.counts() == {READ: 1, VERIFY: 2}, agent.counts()


def test_moved_checkout_fails_run(
    workspace: dict[str, Path], built: str, env: Env, drive_as: Drive, write: Write
) -> None:
    def edit(stem: str) -> None:
        if stem == READ:
            write(workspace["api"] / "mine", "package other\n")

    agent = ScriptedAgent({READ: [read()]}, on_turn=edit)

    with pytest.raises(WorkflowFailed, match="changed the checkout") as exc_info:
        drive_as(Review(work=story_work(built)), env(), agent)
    assert "mine" in str(exc_info.value)


def test_reader_is_handed_story_not_plan(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(built)), env(), agent)

    [first] = agent.args_for(READ)
    assert first["has_story"] is True, first
    assert first["story_path"], first
    assert "plan" not in {key for key in first if "plan" in key}, first


def test_style_only_candidates_are_clean_without_verify_turn(
    built: str, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [read(candidate(issue="rename Json to JSON", category="Style"))]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "clean", report
    assert report.defects == []
    assert agent.calls == [READ]


def test_style_candidates_filtered_while_answered_problems_still_verified(
    built: str, env: Env, drive_as: Drive
) -> None:
    problem = f"{built}/defect-1: the loop never ends"
    agent = ScriptedAgent(
        {
            READ: [read(candidate(issue="rename Json to JSON", category="Style"))],
            VERIFY: [verified(marks=[mark(f"{built}/defect-1", "closed")])],
        }
    )

    report = drive_as(Review(work=story_work(built, (problem,))), env(), agent)

    assert report.status == "clean", report
    assert report.defects == []
    assert report.closed == [f"{built}/defect-1"]
    assert agent.args_for(VERIFY)[0]["candidates"] == []


def test_verdict_reclassified_as_style_is_filtered_out(
    built: str, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent(
        {
            READ: [read(candidate(category="Bug"))],
            VERIFY: [verified(confirmed(1, category="Style"))],
        }
    )

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "clean", report
    assert report.defects == []


@pytest.mark.parametrize(
    "category",
    ["Bug", "Security", "Contract", "Performance", "Test", "Reuse"],
)
def test_blocking_categories_become_defects(
    built: str, env: Env, drive_as: Drive, category: str
) -> None:
    agent = ScriptedAgent(
        {
            READ: [read(candidate(category=category))],
            VERIFY: [verified(confirmed(1, category=category))],
        }
    )

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "findings", report
    assert len(report.defects) == 1


def test_a_remark_is_reported_beside_a_clean_review(built: str, env: Env, drive_as: Drive) -> None:
    """A confirmed finding that leaves nobody with a wrong result sends no one back to the code."""
    agent = ScriptedAgent(
        {READ: [read(candidate(category="Reuse"))], VERIFY: [verified(confirmed(1, category="Reuse", weight="remark"))]}
    )

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert (report.status, report.defects) == ("clean", []), report
    [remark] = report.remarks
    assert remark.payload["target"] == "api/main.go:3", remark
    assert remark.payload["category"] == "Reuse", remark


def test_a_confirmed_verdict_with_no_weight_is_refused() -> None:
    with pytest.raises(ValueError, match="leaves out: weight"):
        Verdict.model_validate(confirmed(1, weight=""))


def test_the_stored_review_counts_every_reading_and_keeps_the_first_head(
    built: str, env: Env, drive_as: Drive, workspace: dict[str, Path], git: Git, write: Write
) -> None:
    api = workspace["api"]
    first_head = git(api, "rev-parse", "HEAD").stdout.strip()
    found = verified(confirmed(1), confirmed(2, weight="remark"))
    drive_as(Review(work=story_work(built)), env(), ScriptedAgent({READ: [read(candidate(), candidate())], VERIFY: [found]}))
    commit(git, write, api, "repair", built)
    problem = f"{built}/defect-1: the loop never ends"
    answered = verified(marks=[mark(f"{built}/defect-1")])
    drive_as(Review(work=story_work(built, (problem,))), env(), ScriptedAgent({READ: [read()], VERIFY: [answered]}))

    held = stored_review(str(spec_dir(built)))

    assert held is not None
    assert (held.readings, held.confirmed, held.closed, held.remarks) == (2, 1, 1, 1), held
    assert held.first_heads[str(api)] == first_head, held
    assert held.heads[str(api)] != first_head, held


def test_a_reading_that_starts_at_an_earlier_one_is_of_a_repair(
    built: str, env: Env, drive_as: Drive, workspace: dict[str, Path], git: Git, write: Write
) -> None:
    problem = f"{built}/defect-1: the loop never ends"
    answered = verified(marks=[mark(f"{built}/defect-1")])
    first = drive_as(Review(work=story_work(built, (problem,))), env(), ScriptedAgent({READ: [read()], VERIFY: [answered]}))
    commit(git, write, workspace["api"], "repair", built)
    second = drive_as(Review(work=story_work(built, (problem,))), env(), ScriptedAgent({READ: [read()], VERIFY: [answered]}))

    assert (first.of_build, second.of_build) == (True, False), (first, second)


def test_a_story_whose_read_commits_were_rewritten_is_read_whole_again(
    built: str, env: Env, drive_as: Drive, workspace: dict[str, Path], git: Git
) -> None:
    api = workspace["api"]
    drive_as(Review(work=story_work(built)), env(), ScriptedAgent({READ: [read()]}))
    read_head = git(api, "rev-parse", "HEAD").stdout.strip()
    git(api, "commit", "--amend", "-q", "--no-edit", "--date=2020-01-01T00:00:00")
    assert git(api, "rev-parse", "HEAD").stdout.strip() != read_head
    run_env = env()

    again = drive_as(Review(work=story_work(built)), run_env, ScriptedAgent({READ: [read()]}))

    assert again.of_build, again
