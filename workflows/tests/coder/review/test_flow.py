from __future__ import annotations

import inspect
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
    read,
    report_json,
    unavailable,
    verified,
)
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.review.value import Verdict
from workhorse_workflows.coder.work_item import CASE, STORY, Work
from workhorse_workflows.kit import find_book_root

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., subprocess.CompletedProcess]
Write = Callable[[Path, str], Path]


def story_work(story: str) -> Work:
    item = WorkItem(id=story, kind=STORY, status="active", payload={"story_id": story})
    return Work(item=item)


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


def test_no_commit_of_the_story_is_clean_without_a_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git
) -> None:
    git(workspace["api"], "reset", "-q", "--hard", "main")
    agent = ScriptedAgent({})

    report = drive_as(Review(work=story_work(story)), env(), agent)

    assert report.status == "clean", report
    assert agent.calls == []


def test_confirmed_candidate_is_a_case_naming_the_work_its_rule_and_its_source(
    built: str, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})
    work = story_work(built)
    run_env = env()

    report = drive_as(Review(work=work), run_env, agent)

    assert report.status == "findings", report
    [found] = report.cases
    assert found.kind == CASE
    assert found.payload["item"] == work.item.id
    assert "api/main.go:3" in found.payload["summary"], found
    assert (found.payload["rule"], found.payload["source"]) == ("every loop has a bound", "criterion 1")
    assert report_json(run_env.writer.run_dir)["status"] == "findings"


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


def test_reader_is_handed_the_decisions_its_story_wrote_and_no_other(
    built: str, env: Env, drive_as: Drive, write: Write, code_repos: dict[str, Path]
) -> None:
    root = find_book_root(code_repos["api"])
    mine = write(root / "services/api/decisions/one-file.md", f"story: {built} keep-links\nstatus: accepted\n\nTwo copies lose links.\n")
    write(root / "services/api/decisions/older.md", "story: none\nstatus: accepted\n\nKeys are short.\n")
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(built)), env(), agent)

    [first] = agent.args_for(READ)
    assert first["written_decisions"] == [str(mine)], first


def test_a_later_reader_is_handed_only_the_decisions_changed_since_the_last_reading(
    built: str, env: Env, drive_as: Drive, git: Git, write: Write, code_repos: dict[str, Path]
) -> None:
    root = find_book_root(code_repos["api"])
    page = f"story: {built}\nstatus: accepted\n\nTwo copies lose links.\n"
    write(root / "services/api/decisions/settled.md", page)
    revised = write(root / "services/api/decisions/revised.md", page)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "docs: settle two decisions")
    first = drive_as(Review(work=story_work(built)), env(), ScriptedAgent({READ: [read()]}))
    revised.write_text(page + "\nA third copy keeps them.\n", encoding="utf-8")
    added = write(root / "services/api/decisions/added.md", page)
    commit(git, write, code_repos["api"], "repair", built)
    later = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    drive_as(Review(work=story_work(built).model_copy(update={"read": first.read})), env(), later)

    assert later.args_for(READ)[0]["written_decisions"] == [str(added), str(revised)]
    assert len(later.args_for(VERIFY)[0]["written_decisions"]) == 3


def test_the_verifier_is_told_where_the_story_and_the_approved_pages_are(
    built: str, env: Env, drive_as: Drive, code_repos: dict[str, Path]
) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    drive_as(Review(work=story_work(built)), env(), agent)

    [turn] = agent.args_for(VERIFY)
    root = find_book_root(code_repos["api"])
    prompt = (Path(inspect.getfile(Review)).parent / "prompts/review-verify.md").read_text(encoding="utf-8")
    assert turn["story_path"] and turn["book_root"] == str(root), turn
    assert Path(turn["service_books"]).is_relative_to(root), turn
    for name in ("story_path", "book_root", "service_books", "product_dir"):
        assert turn[name] and name in prompt, name


def test_style_only_candidates_are_clean_without_verify_turn(
    built: str, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [read(candidate(issue="rename Json to JSON", category="Style"))]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert report.status == "clean", report
    assert report.cases == []
    assert agent.calls == [READ]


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
    assert report.cases == []


@pytest.mark.parametrize(
    "category",
    ["Bug", "Security", "Contract", "Performance", "Test", "Reuse"],
)
def test_every_other_category_that_breaks_a_rule_becomes_a_case(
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
    assert len(report.cases) == 1


def test_a_finding_no_approved_rule_covers_is_a_remark_beside_a_clean_review(built: str, env: Env, drive_as: Drive) -> None:
    found = verified(confirmed(1, category="Reuse", rule="", source=""))
    agent = ScriptedAgent({READ: [read(candidate(category="Reuse"))], VERIFY: [found]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert (report.status, report.cases) == ("clean", []), report
    [remark] = report.remarks
    assert remark.payload["target"] == "api/main.go:3", remark
    assert remark.payload["category"] == "Reuse", remark


@pytest.mark.parametrize("left_out", [("test",), ("failure",), ("test", "failure"), ("rule", "source")], ids="-".join)
def test_a_finding_with_no_failing_test_of_something_asked_for_sends_nothing_back(
    built: str, env: Env, drive_as: Drive, left_out: tuple[str, ...]
) -> None:
    verdict = {**confirmed(1), **dict.fromkeys(left_out, "")}
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(verdict)]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert (report.status, len(report.cases), len(report.remarks)) == ("clean", 0, 1), report


def test_a_case_carries_the_test_that_fails_and_what_it_printed(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    [found] = drive_as(Review(work=story_work(built)), env(), agent).cases

    assert found.payload["test"] == "go test -run TestLoop ./...", found
    assert found.payload["failure"] == "FAIL: TestLoop timed out", found


def test_a_rule_with_no_source_is_refused() -> None:
    with pytest.raises(ValueError, match="leaves out: source"):
        Verdict.model_validate(confirmed(1, source=""))


def test_the_spec_folder_holds_what_the_reading_found(built: str, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(work=story_work(built)), env(), agent)

    assert stored_review(str(spec_dir(built))) == report
