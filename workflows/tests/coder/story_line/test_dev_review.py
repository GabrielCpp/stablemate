"""The story line's dev, review and QA send-back loop."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ostler import Ostler
from workhorse.artifacts import ArtifactWriter
from workhorse.pyflow import Continue, WorkflowFailed
from workhorse.pyflow.driver import read_resume
from workhorse.pyflow.engine import RunEnv
from workhorse.records import parse_checkpoint

from workhorse_workflows.coder.work_item import work
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse.worklist import WorkItem
from workhorse_workflows.coder.work_item import DEFECT, Outcome, defect, story_of
from workhorse_workflows.coder.story_line import Coder
from coder.story_line.stubs import EPIC, OutcomeStatus, _Agent, _StubFlow, _Sub, _booked_epic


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
            if self.calls.count("Qa") != 1:
                return Outcome(status="passed")
            found = defect(child.work, "acme/src/links.py:12", "relative url accepted", "reject it")
            return Outcome(status="refix", defects=[found])

    sub = _Refixing(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Dev") == 2, sub.calls
    assert sub.calls.count("Qa") == 2, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(DEFECT)
    assert [d.payload["summary"] for d in filed] == ["acme/src/links.py:12: relative url accepted"], filed
    assert all(d.id.startswith(f"{story_of(sub.calls_to('Qa')[0].work.item)}") for d in filed)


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

    class _Refixing(_Sub):
        def _qa(self, child: _StubFlow) -> Outcome:
            outcome = super()._qa(child)
            if outcome.status == "refix":
                return Outcome(status="refix", defects=[defect(child.work, "acme/services/api", "the claim fails", "state it")])
            return outcome

    sub = _Refixing(repo, qa_statuses=["refix", "passed"]).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Qa") == 2, sub.calls
    assert sub.calls.count("Dev") == 2, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(DEFECT)
    assert [d.payload["summary"] for d in filed] == ["acme/services/api: the claim fails"], filed


def test_qa_is_handed_the_work(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _booked_epic(epic, write, git)
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    [handed] = sub.calls_to("Qa")
    assert handed.work.item.kind == "story", handed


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
    sub = _Sub(repo, qa_statuses=["refix", "passed"]).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Qa", "Dev", "Review", "Qa"], sub.calls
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


def test_a_run_killed_in_qa_resumes_on_qa_without_replaying_dev(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resume hands its parked scope to the first handoff its state makes, so the state that kills in QA makes no handoff before it."""
    repo = epic()
    _Sub(repo, explode={"Qa"}).install(monkeypatch)
    run_env = env()
    run_dir = run_env.writer.run_dir

    with pytest.raises(RuntimeError, match="killed during Qa"):
        drive_flow(Coder(), run_env, _Agent())

    checkpoint = parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    resume = read_resume(checkpoint)
    assert resume.state == "qa", resume
    assert resume.flow == "Coder", resume

    sub = _Sub(repo).install(monkeypatch)
    result = drive_flow(Coder(**resume.inputs), env(run_dir=run_dir), _Agent(), resume)

    assert result.status == "skipped", result
    assert "Dev" not in sub.calls, sub.calls
    assert sub.calls == ["Qa"], sub.calls
    assert [c.work.item.payload["epic"] for c in sub.calls_to("Qa")] == [EPIC], "the epic is read back, not carried"


def test_the_second_repair_starts_with_a_look_back_with_the_open_defects(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    laps: list[OutcomeStatus] = ["refix", "passed"]
    sub = _Sub(repo, qa_statuses=laps, resolve_text="cover every answer in one pass").install(monkeypatch)
    sub.reports = [
        ReviewOutcome(status="findings", defects=[_defect("STORY-1", 2, "src/links.py:2: case 2 is missed")])
    ]

    drive_flow(Coder(), env(), _Agent())

    asked = sub.calls_to("Resolve")
    assert len(asked) == 1, sub.calls
    assert asked[0].operator_mode == "auto"
    assert asked[0].ask.note.startswith("dev was entered 2 times for STORY-1"), asked[0].ask
    assert "STORY-1/defect-2: src/links.py:2: case 2 is missed" in asked[0].ask.note
    devs = sub.calls_to("Dev")
    assert [d.work.note for d in devs] == [""] * 2 + ["cover every answer in one pass"]


def test_the_fifth_look_back_of_a_story_goes_to_the_operator_with_every_earlier_answer(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    spent: list[OutcomeStatus] = ["refix"] * 10
    sub = _Sub(repo, qa_statuses=[*spent, "passed"], resolve_text="cover every answer in one pass").install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    asked = sub.calls_to("Resolve")
    assert [a.operator_mode for a in asked] == ["auto"] * 4 + ["operator"], sub.calls
    assert [a.ask.note.count("cover every answer in one pass") for a in asked] == [0, 1, 2, 3, 4]


def test_each_story_has_its_own_look_backs(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(count=2)
    story: list[OutcomeStatus] = ["refix", "refix", "passed"]
    sub = _Sub(repo, qa_statuses=story * 2, resolve_text="cover every answer").install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    asked = sub.calls_to("Resolve")
    assert [a.ask.item.id for a in asked] == ["STORY-1", "STORY-2"], sub.calls
    assert [a.operator_mode for a in asked] == ["auto", "auto"]


@pytest.mark.parametrize("mode", ["human", "operator"])
def test_a_run_a_person_answers_keeps_the_look_back_for_them(
    mode: Any,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    laps: list[OutcomeStatus] = ["refix", "refix", "passed"]
    sub = _Sub(repo, qa_statuses=laps, resolve_text="keep the url relative").install(monkeypatch)

    drive_flow(Coder(operator_mode=mode), env(), _Agent())

    assert [a.operator_mode for a in sub.calls_to("Resolve")] == [mode]


def test_an_empty_worklist_goes_from_pick_straight_to_ship(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    class _Bare(Coder):
        def start(self) -> Continue:
            return Continue(None, self.pick)

    run_env = env()

    result = drive_flow(_Bare(), run_env, _Agent())

    assert result is None
    assert sub.calls == [], sub.calls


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

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "Qa"], sub.calls
    second = sub.calls_to("Dev")[1]
    assert any("relative url accepted" in line for line in second.work.problems), second.work
    assert work.worklist(run_env.writer.run_dir).items(DEFECT)[0].status == "active"


def test_what_a_reading_of_a_repair_leaves_open_is_debt_and_the_story_goes_on_to_qa(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    kept, brought = (_defect("STORY-1", n, f"src/links.py:{n}: case {n} is missed") for n in (1, 2))
    for found in (kept, brought):
        found.payload.update(target=f"src/links.py:{found.id[-1]}", category="Bug", cause="bound it")
    sub.reports = [
        ReviewOutcome(status="findings", defects=[kept]),
        ReviewOutcome(status="findings", defects=[brought], still_open=[kept.id]),
    ]
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "Qa"], sub.calls
    assert work.worklist(run_env.writer.run_dir).items(DEFECT) == []
    filed = {record.summary for record in Ostler(repo).records().records}
    assert filed == {"src/links.py:1: case 1 is missed", "src/links.py:2: case 2 is missed"}, filed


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

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "Qa"], sub.calls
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

    assert sub.calls == ["Spec", "Dev", "Review", "Resolve", "Review", "Qa"], sub.calls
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


def test_dirty_repo_after_spec_fails_naming_spec(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()

    class _Dirty(_Sub):
        def _spec(self, child: _StubFlow) -> Outcome:
            (self._tree(child) / "src" / "stray.py").parent.mkdir(parents=True, exist_ok=True)
            (self._tree(child) / "src" / "stray.py").write_text("x = 1\n", encoding="utf-8")
            return super()._spec(child)

    sub = _Dirty(repo).install(monkeypatch)

    with pytest.raises(WorkflowFailed, match="spec left uncommitted changes"):
        drive_flow(Coder(), env(), _Agent())

    assert "Dev" not in sub.calls, sub.calls
