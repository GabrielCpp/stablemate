"""The story line's dev, review and QA send-back loop."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.artifacts import ArtifactWriter
from workhorse.pyflow import Continue, WorkflowFailed
from workhorse.pyflow.driver import read_resume
from workhorse.pyflow.engine import RunEnv
from workhorse.records import parse_checkpoint

from workhorse_workflows.kit.qa import runner as qa_runner
from workhorse_workflows.coder.shared import work
from workhorse_workflows.coder.shared.schemas.review import ReviewOutcome
from workhorse.worklist import WorkItem
from workhorse_workflows.coder.work_item import DEFECT, Outcome, defect, story_of
from workhorse_workflows.coder.story_line import Coder
from coder.story_line.stubs import BLOCK_REASON, EPIC, OutcomeStatus, _Agent, _StubFlow, _Sub, _booked_epic, _subjects


def test_a_refix_files_each_defect_against_the_item_and_sends_the_story_back_to_its_dev_owner(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """QA's defects land on the worklist as defect items of the story, and the dev owner answers them."""
    repo = epic()

    class _Refixing(_Sub):
        def _qa(self, child: _StubFlow) -> Outcome:
            if self.calls.count("ScenarioQa") != 1:
                return Outcome(status="passed")
            found = defect(child.work, "acme/src/links.py:12", "relative url accepted", "reject it")
            return Outcome(status="refix", defects=[found])

    sub = _Refixing(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Dev") == 2, sub.calls
    assert sub.calls.count("ScenarioQa") == 2, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(DEFECT)
    assert [d.payload["summary"] for d in filed] == ["acme/src/links.py:12: relative url accepted"], filed
    assert all(d.id.startswith(f"{story_of(sub.calls_to('ScenarioQa')[0].work.item)}") for d in filed)


def test_a_book_refix_reaches_the_dev_owner_and_the_books_judge_again(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A claim the service book proves false goes back to the dev owner, and the books judge the code that answers it."""
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo, book_statuses=["refix", "passed"]).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.book_calls == ["BookQa", "BookQa"], sub.book_calls
    assert sub.calls.count("Dev") == 2, sub.calls
    assert "ScenarioQa" not in sub.calls, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(DEFECT)
    assert [d.payload["summary"] for d in filed] == ["acme/services/api: the claim fails"], filed


def test_book_qa_is_handed_the_work_and_the_play_budget(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(book_play_minutes=9), env(), _Agent())

    [handed] = sub.book_seen
    assert handed.work.item.kind == "story", handed
    assert handed.play_minutes == 9, handed


def test_a_finding_still_open_at_commit_is_owned_by_a_follow_up_filed_for_its_cause(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The commit files one follow-up that owns the finding, records the escape, and goes on."""
    repo = epic()

    class _Leaving(_Sub):
        def _dev(self, child: _StubFlow) -> Outcome:
            outcome = super()._dev(child)
            held = work.worklist(self.run_dir)
            work.file(
                held,
                work.finding_items(child.work.item.id, "review", 1, [{"issue": "relative url accepted"}]),
                by="review",
            )
            return outcome

    sub = _Leaving(repo).install(monkeypatch)
    run_env = env()
    sub.run_dir = run_env.writer.run_dir

    drive_flow(Coder(), run_env, _Agent())

    held = work.worklist(run_env.writer.run_dir)
    assert len(sub.calls_to("Dev")) >= 1, sub.calls
    assert len(work.escapes(held, "STORY-1")) == 1, held.items()
    assert work.open_findings(held, "STORY-1") == []


def test_the_story_is_specified_before_dev_and_a_refix_does_not_specify_again(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The spec pass runs once, before the first dev turn."""
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo, book_statuses=["refix", "passed"]).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review"], sub.calls
    assert len(sub.calls_to("Spec")) == 1, sub.calls


def test_an_item_with_no_open_finding_commits_without_a_second_dev_turn(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert len(sub.calls_to("Dev")) == 1, sub.calls


def test_spec_replan_sends_the_story_to_replan(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(count=2)

    class _ReplanFirst(_Sub):
        def _spec(self, child: _StubFlow) -> Outcome:
            if story_of(child.work.item) == "STORY-1" and self.calls.count("Spec") == 1:
                return Outcome(status="replan", notes=BLOCK_REASON)
            return Outcome(status="passed")

    sub = _ReplanFirst(repo).install(monkeypatch)
    agent = _Agent()

    result = drive_flow(Coder(), env(), agent)

    assert result.status == "skipped", result
    assert agent.calls == [], agent.calls
    assert sub.replans == [BLOCK_REASON], sub.replans
    assert sub.calls.count("Replan") == 1, sub.calls
    specified = [story_of(c.work.item) for c in sub.calls_to("Spec")]
    assert specified.count("STORY-1") == 2, specified
    assert sub.calls.count("ScenarioQa") == 2, sub.calls
    assert "feat(acme): story STORY-1" in _subjects(repo), _subjects(repo)


def test_a_run_killed_in_qa_resumes_on_the_scenario_qa_without_replaying_the_book_lane(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resume hands its parked scope to the first handoff its state makes, so the state that kills in scenario QA makes no book handoff before it."""
    repo = epic()
    _Sub(repo, explode={"ScenarioQa"}).install(monkeypatch)
    run_env = env()
    run_dir = run_env.writer.run_dir

    with pytest.raises(RuntimeError, match="killed during ScenarioQa"):
        drive_flow(Coder(), run_env, _Agent())

    checkpoint = parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    resume = read_resume(checkpoint)
    assert resume.state == "qa", resume
    assert resume.flow == "Coder", resume

    sub = _Sub(repo).install(monkeypatch)
    result = drive_flow(Coder(**resume.inputs), env(run_dir=run_dir), _Agent(), resume)

    assert result.status == "skipped", result
    assert "Dev" not in sub.calls, sub.calls
    assert sub.calls == ["ScenarioQa"], sub.calls
    assert sub.book_calls == [], sub.book_calls
    assert [c.work.item.payload["epic"] for c in sub.calls_to("ScenarioQa")] == [EPIC], "the epic is read back, not carried"


def test_a_follow_up_on_the_worklist_is_picked_before_the_next_story_and_skips_specify(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(count=2)

    class _Filing(_Sub):
        def _dev(self, child: _StubFlow) -> Outcome:
            outcome = super()._dev(child)
            if child.work.item.id == "STORY-1" and self.calls.count("Dev") == 1:
                held = work.worklist(self.run_dir)
                parent = work.find(held, "STORY-1")
                assert parent is not None
                work.file(
                    held,
                    work.follow_up_items(held, parent, [{"title": "Repair links", "reason": "bad url"}]),
                    by="dev",
                )
            return outcome

    sub = _Filing(repo).install(monkeypatch)
    run_env = env()
    sub.run_dir = run_env.writer.run_dir

    drive_flow(Coder(), run_env, _Agent())

    built = [c.work.item.id for c in sub.calls_to("Dev")]
    assert [w.split("/")[0] for w in built] == ["STORY-1", "STORY-1", "STORY-2"], built
    assert "follow-up" in built[1], built
    assert [story_of(c.work.item) for c in sub.calls_to("Spec")] == ["STORY-1", "STORY-2"], sub.calls
    assert sub.calls[:5] == ["Spec", "Dev", "Review", "ScenarioQa", "Dev"], sub.calls


def test_dev_churn_asks_resolve_and_reenters_dev_with_answer(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    laps: list[OutcomeStatus] = ["refix", "refix", "refix", "refix", "refix", "passed"]
    sub = _Sub(repo, qa_statuses=laps, resolve_text="keep the url relative").install(monkeypatch)

    result = drive_flow(Coder(), env(), _Agent())

    assert result.status == "skipped", result
    asked = sub.calls_to("Resolve")
    assert len(asked) == 1, sub.calls
    assert asked[0].ask.note.startswith("dev was entered 5 times for STORY-1"), asked[0].ask
    assert asked[0].operator_mode == "operator"
    devs = sub.calls_to("Dev")
    assert len(devs) == 6, sub.calls
    assert [d.work.note for d in devs[:5]] == [""] * 5
    assert devs[5].work.note == "keep the url relative", devs[5].work.note


def test_a_story_none_of_whose_services_has_a_book_goes_to_scenario_qa(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(services="services: [app]\n")
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "ScenarioQa"], sub.calls
    assert sub.book_calls == [], sub.book_calls


def test_an_empty_worklist_goes_from_pick_straight_to_ship(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    released: list[str] = []
    monkeypatch.setattr(qa_runner, "release_copy", lambda _log, **kw: released.append(kw["lease"]))

    class _Bare(Coder):
        def start(self) -> Continue:
            return Continue(None, self.pick)

    run_env = env()

    result = drive_flow(_Bare(), run_env, _Agent())

    assert result is None
    assert sub.calls == [], sub.calls
    assert released == [qa_runner.copy_lease(run_env.writer.run_id)], released


def _defect(item: str, n: int = 1, summary: str = "relative url accepted") -> WorkItem:
    return WorkItem(
        id=f"{item}/defect-{n}", kind=DEFECT, status="pending", payload={"item": item, "summary": summary}
    )


def test_review_defect_sends_back_to_dev(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    sub.reports = [ReviewOutcome(status="findings", defects=[_defect("STORY-1")]), ReviewOutcome(status="clean")]
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "ScenarioQa"], sub.calls
    second = sub.calls_to("Dev")[1]
    assert any("relative url accepted" in line for line in second.work.problems), second.work
    assert work.worklist(run_env.writer.run_dir).items(DEFECT)[0].status == "active"


def test_review_closed_prunes_defect(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    sub.reports = [
        ReviewOutcome(status="findings", defects=[_defect("STORY-1")]),
        ReviewOutcome(status="clean", closed=["STORY-1/defect-1"]),
    ]
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "ScenarioQa"], sub.calls
    assert work.worklist(run_env.writer.run_dir).items(DEFECT) == []


def test_unread_asks_resolve_then_rereads(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo, resolve_text="the reader is back").install(monkeypatch)
    sub.reports = [ReviewOutcome(status="unread", summary="no reader"), ReviewOutcome(status="clean")]

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Resolve", "Review", "ScenarioQa"], sub.calls
    assert sub.calls_to("Resolve")[0].ask.note == "no reader"


def test_dirty_repo_after_dev_fails_naming_dev(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()

    class _Dirty(_Sub):
        def _dev(self, child: _StubFlow) -> Outcome:
            outcome = super()._dev(child)
            (self._tree(child) / "src" / "stray.py").write_text("x = 1\n", encoding="utf-8")
            return outcome

    sub = _Dirty(repo).install(monkeypatch)

    with pytest.raises(WorkflowFailed, match="dev left uncommitted changes"):
        drive_flow(Coder(), env(), _Agent())

    assert "Review" not in sub.calls, sub.calls
