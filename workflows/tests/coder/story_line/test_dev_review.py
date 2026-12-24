"""The story line's one loop: build every case, play them, read the new code for the missing ones."""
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

from workhorse_workflows.coder.work_item import work
from workhorse_workflows.coder.qa.value import BaseRed
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse.worklist import WorkItem
from workhorse_workflows.coder.work_item import CASE, Outcome, case, story_of
from workhorse_workflows.coder.story_line import Coder
from coder.story_line.stubs import EPIC, OutcomeStatus, _Agent, _StubFlow, _Sub, _booked_epic
from _epics import epics_root


def test_a_red_play_files_each_case_against_the_item_and_sends_the_story_back_to_its_dev_owner(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """QA's red cases land on the worklist as cases of the story, and the dev owner is handed them."""
    repo = epic()

    class _Refixing(_Sub):
        def _qa(self, child: _StubFlow) -> Outcome:
            if self.calls.count("Qa") != 1:
                return Outcome(status="passed")
            found = case(child.work, "acme/src/links.py:12", "relative url accepted")
            return Outcome(status="refix", cases=[found])

    sub = _Refixing(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Dev") == 2, sub.calls
    assert sub.calls.count("Qa") == 2, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(CASE)
    assert [d.payload["summary"] for d in filed] == ["acme/src/links.py:12: relative url accepted"], filed
    assert all(d.id.startswith(f"{story_of(sub.calls_to('Qa')[0].work.item)}") for d in filed)
    assert sub.calls_to("Dev")[1].work.problems == [f"{filed[0].id}: acme/src/links.py:12: relative url accepted"]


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
                return Outcome(status="refix", cases=[case(child.work, "acme/services/api", "the claim fails")])
            return outcome

    sub = _Refixing(repo, qa_statuses=["refix", "passed"]).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Qa") == 2, sub.calls
    assert sub.calls.count("Dev") == 2, sub.calls
    filed = work.worklist(run_env.writer.run_dir).items(CASE)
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

    assert sub.calls == ["Spec", "Dev", "Qa", "Dev", "Qa", "Review"], sub.calls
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


def _case(item: str, n: int = 1) -> WorkItem:
    return WorkItem(
        id=f"{item}/case-{n}",
        kind=CASE,
        status="pending",
        payload={
            "item": item,
            "summary": f"src/links.py:{n}: case {n} is missed",
            "rule": f"rule {n}",
            "source": f"criterion {n}",
            "target": f"src/links.py:{n}",
            "category": "Bug",
            "cause": "read",
        },
    )


def _line(item: str, n: int) -> str:
    return f"{item}/case-{n}: src/links.py:{n}: case {n} is missed Rule: rule {n} Source: criterion {n}"


FOUND = ["Spec", "Dev", "Qa", "Review", "Dev", "Qa", "Review"]


@pytest.mark.parametrize("step", range(1, len(FOUND) + 1), ids=[f"{n}-{name}" for n, name in enumerate(FOUND, 1)])
def test_a_run_killed_at_any_step_resumes_on_that_step_with_every_case_found(
    step: int,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resume hands its parked scope to the first handoff its state makes, so a state makes no other handoff before it."""
    repo = epic()
    found = ReviewOutcome(status="findings", cases=[_case("STORY-1", 1), _case("STORY-1", 2)], read={"/api": "a1"})
    killed = _Sub(repo, killed_at=step).install(monkeypatch)
    killed.reports = [found]
    run_env = env()
    run_dir = run_env.writer.run_dir

    with pytest.raises(RuntimeError, match=f"killed during {FOUND[step - 1]}"):
        drive_flow(Coder(), run_env, _Agent())

    resume = read_resume(parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text()))
    sub = _Sub(repo).install(monkeypatch)
    sub.reports = [found] if step <= FOUND.index("Review") + 1 else []
    drive_flow(Coder(**resume.inputs), env(run_dir=run_dir), _Agent(), resume)

    assert killed.calls == FOUND[:step]
    assert sub.calls == FOUND[step - 1:], "the resume replays the killed step and nothing before it"
    assert all(c.work.item.payload["epic"] == EPIC for c in sub.seen), "the epic is read back, not carried"
    lines = [_line("STORY-1", 1), _line("STORY-1", 2)]
    assert [c.work.problems for c in sub.calls_to("Dev")][-1:] == ([lines] if "Dev" in FOUND[step - 1:] else [])
    assert sub.reviewed[-1].read == {"/api": "a1"}
    [story] = work.worklist(run_dir).items("story")
    assert story.status == "done", story


def test_the_cases_a_reading_found_are_built_and_the_next_reading_starts_where_it_ended(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    sub.reports = [
        ReviewOutcome(status="findings", cases=[_case("STORY-1", 1), _case("STORY-1", 2)], read={"/api": "a1", "/web": "b1"}),
        ReviewOutcome(status="findings", cases=[_case("STORY-1", 3)], read={"/api": "a2"}),
    ]
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls == ["Spec", *["Dev", "Qa", "Review"] * 3], sub.calls
    assert [w.read for w in sub.reviewed] == [{}, {"/api": "a1", "/web": "b1"}, {"/api": "a2", "/web": "b1"}]
    lines = [_line("STORY-1", n) for n in (1, 2, 3)]
    assert sub.calls_to("Dev")[1].work.problems == lines[:2]
    assert sub.calls_to("Dev")[2].work.problems == lines
    [story] = work.worklist(run_env.writer.run_dir).items("story")
    assert story.status == "done", story


def test_every_later_coding_turn_holds_the_cases_of_every_earlier_one(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()

    class _Red(_Sub):
        def _qa(self, child: _StubFlow) -> Outcome:
            n = self.calls.count("Qa")
            return Outcome(status="refix", cases=[_case("STORY-1", n)]) if n < 3 else Outcome(status="passed")

    sub = _Red(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert [len(d.work.problems) for d in sub.calls_to("Dev")] == [0, 1, 2]


def test_a_story_that_spends_its_coding_turns_asks_the_operator_with_every_case(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()

    class _Red(_Sub):
        def _qa(self, child: _StubFlow) -> Outcome:
            n = self.calls.count("Qa")
            return Outcome(status="refix", cases=[_case("STORY-1", n)]) if n < 5 else Outcome(status="passed")

    sub = _Red(repo, resolve_text="keep one parser").install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    [asked] = sub.calls_to("Resolve")
    assert sub.calls[: sub.calls.index("Resolve")].count("Dev") == 4, sub.calls
    assert asked.operator_mode == "operator"
    assert asked.ask.note.startswith("dev was entered 4 times for STORY-1"), asked.ask
    assert asked.ask.problems == [_line("STORY-1", n) for n in (1, 2, 3, 4)], asked.ask
    assert sub.calls_to("Dev")[4].work.note == "keep one parser"


def test_each_story_has_its_own_coding_turns(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(count=2)
    story: list[OutcomeStatus] = ["refix", "refix", "refix", "passed"]
    sub = _Sub(repo, qa_statuses=story * 2).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls.count("Dev") == 8, sub.calls
    assert "Resolve" not in sub.calls, sub.calls


@pytest.mark.parametrize("mode", ["auto", "human"])
def test_an_unread_story_asks_in_the_mode_of_the_run_then_is_read_again(
    mode: Any,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo, resolve_text="the reader is back").install(monkeypatch)
    sub.reports = [ReviewOutcome(status="unread", summary="no reader"), ReviewOutcome(status="clean")]

    drive_flow(Coder(operator_mode=mode), env(), _Agent())

    assert sub.calls == ["Spec", "Dev", "Qa", "Review", "Resolve", "Review"], sub.calls
    [asked] = sub.calls_to("Resolve")
    assert (asked.ask.note, asked.operator_mode) == ("no reader", mode)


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


def test_a_journey_red_on_the_new_base_goes_back_to_the_last_story_and_the_branch_joins_again(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run ships only once a join comes back green, and the repair is the last story's own work."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    finished: list[bool] = []
    build = sub._dev

    def dev(child: Any) -> Any:
        slug = story_of(child.work.item)
        story = epics_root() / EPIC / "stories" / slug / "story.md"
        finished.append("QA passed" in story.read_text(encoding="utf-8"))
        return build(child)

    monkeypatch.setattr(sub, "_dev", dev)
    sub.install(monkeypatch)
    sub.join_reds = [[BaseRed(service="acme.api", journey="Follow a link", report="/r/report.md")]]
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.join_calls == ["Join", "Join"]
    assert sub.ship_calls == ["Ship"]
    stories = [story_of(child.work.item) for child in sub.calls_to("Dev")]
    assert stories[-1] == stories[-2], stories
    (told,) = sub.calls_to("Dev")[-1].work.problems
    assert "acme.api Follow a link" in told and "/r/report.md" in told, told
    assert not finished[-1], "the reopened story still read as finished when dev began"
    assert sub.join_seen[0].branch == sub.ship_seen[0].branch
