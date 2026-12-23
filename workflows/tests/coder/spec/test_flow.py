"""Composition tests for the `spec` flow."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import pytest
from workhorse.pyflow import Done, Workflow, WorkflowFailed
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.failure import TurnDeadlineExceeded

import workhorse_workflows.coder.qa.nodes as book_nodes
from coder.dev.conftest import ResolveStandIn
from coder.spec.conftest import EPIC, STORY, STORY_REL, served_by, work
from workhorse.worklist import WorkItem
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import owner_profile
from workhorse_workflows.coder.spec.spec import Spec, unbooked_message
from workhorse_workflows.coder.spec import spec as spec_module
from workhorse_workflows.coder.work_item import Outcome, Work
from workhorse_workflows.coder.qa.value import BookPlay
from _epics import epics_root

BLOCK_NOTE = "the slug contract is ambiguous"
OPERATOR_ANSWER = "One slug per locale."
CASE = f"{STORY}/case-1: an unknown slug answers 500"


class _Checks:
    """The book tool's `check`, scripted by the exit code of each call."""

    def __init__(self, *exits: int) -> None:
        self.exits = list(exits)
        self.argv: list[list[str]] = []

    def __call__(self, argv: list[str], cwd: Path) -> BookPlay:
        self.argv.append(argv)
        code = self.exits.pop(0) if self.exits else 0
        return BookPlay(exit_code=code, output="" if code == 0 else "claim unreadable")


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> ResolveStandIn:
    stand_in = ResolveStandIn()
    stand_in.answer = OPERATOR_ANSWER
    monkeypatch.setattr(spec_module, "Resolve", stand_in.flow)
    return stand_in


@pytest.fixture
def booked(
    docs: Path,
    alongside: Path,
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> _Checks:
    """A story naming `api`, whose executable book exists and checks green."""
    served_by(docs, write, "api", covered=("api",))
    checks = _Checks()
    monkeypatch.setattr(book_nodes, "play_tool", checks)
    return checks


class _Agent:
    """The owner turn, scripted on the axes the states branch on."""

    def __init__(self, *, statuses: tuple[str, ...] = ("documented",), cut: int = 0, page: bool = False) -> None:
        self.page = page
        self.statuses = list(statuses)
        self.cut = cut
        self.nodes: list[Any] = []
        self.kwargs: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.args: list[dict[str, Any]] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        self.calls.append(stem)
        data = ctx.as_dict()
        self.args.append(data)
        if self.page:
            written = Path(data["service_books"]) / "api" / "journeys" / "x.py"
            written.parent.mkdir(parents=True, exist_ok=True)
            written.write_text("JOURNEY = 1\n", encoding="utf-8")
        self.nodes.append(node)
        self.kwargs.append(kwargs)
        if self.cut:
            self.cut -= 1
            raise TurnDeadlineExceeded(stem, node.deadline, node.deadline + 1.0)
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        notes = BLOCK_NOTE if status == "blocked" else f"specified on pass {len(self.calls)}"
        return f"(scripted) {node.prompt}", {"status": status, "notes": notes}

    def author_args(self) -> list[dict[str, Any]]:
        return self.args


def _subjects(root: Path) -> list[str]:
    return subprocess.run(
        ["git", "log", "--format=%s"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.splitlines()


def _dirty(root: Path) -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_an_unresolvable_story_fails_before_anything_else(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    blank = Work(item=WorkItem(id="", kind="story"))

    with pytest.raises(WorkflowFailed, match="nothing to specify"):
        drive_flow(Spec(work=blank), env(), _Agent())


def test_a_story_naming_no_service_passes_with_no_turn(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = _Agent()

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result == Outcome(status="passed"), result
    assert agent.calls == [], agent.calls


def test_a_story_naming_a_service_without_a_book_fails_the_run_naming_it(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
) -> None:
    served_by(docs, write, "api", "web", covered=("api",))
    agent = _Agent()

    with pytest.raises(WorkflowFailed) as refused:
        drive_flow(Spec(work=work()), env(), agent)

    assert str(refused.value) == unbooked_message(["web"], docs / "services"), refused.value
    assert agent.calls == [], agent.calls


def test_a_story_that_never_said_its_services_fails_the_run_before_any_turn(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
) -> None:
    served_by(docs, write, "api", covered=("api",), under="services/acme")
    story = epics_root() / STORY_REL / "story.md"
    text = story.read_text(encoding="utf-8")
    kept = [line for line in text.splitlines(keepends=True) if not line.startswith("services:")]
    write(story, "".join(kept))
    agent = _Agent()

    refused = env()
    with pytest.raises(WorkflowFailed, match="no `services:` list"):
        drive_flow(Spec(work=work()), refused, agent)

    assert agent.calls == [], agent.calls
    assert not (refused.writer.run_dir / "checkpoint.json").exists(), "a resume would keep the refused story's old front matter"


def test_a_surface_book_under_a_service_is_a_book(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    served_by(docs, write, "api", "web", covered=("api",))
    write(docs / "services" / "web" / "http" / "service.py", "SERVICE = 1\n")
    monkeypatch.setattr(book_nodes, "play_tool", _Checks())
    agent = _Agent()

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result.status == "passed", result
    assert len(agent.calls) == 1, agent.calls


def test_a_documented_turn_with_a_passing_check_commits_the_book_and_passes(
    docs: Path,
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = _Agent(page=True)

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result == Outcome(status="passed"), result
    assert [argv[2:] for argv in booked.argv] == [["ostler.book", "check", "services.api", "--app", str(docs), "--before-build"]]
    assert _subjects(docs).count("docs(acme): specify STORY-1 in the book") == 1, _subjects(docs)
    assert _dirty(docs) == "", _dirty(docs)
    assert story_folder.spec_book_paths(agent.author_args()[0]["spec_dir"]) == ("services/api/journeys/x.py",)
    brief = agent.author_args()[0]
    assert brief["epic_path"].endswith(f"{EPIC}/epic.md"), brief
    assert brief["book_services"] == ["api"], brief
    assert brief["report"] == "" and brief["operator_context"] == "", brief


def test_a_file_dirty_before_the_run_stays_out_of_the_commit(
    docs: Path,
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    (docs / "scratch.txt").write_text("not this run's\n", encoding="utf-8")

    drive_flow(Spec(work=work()), env(), _Agent(page=True))

    assert _dirty(docs) == "?? scratch.txt", _dirty(docs)
    assert "scratch.txt" not in subprocess.run(
        ["git", "ls-files"], cwd=docs, check=True, capture_output=True, text=True
    ).stdout


def test_the_turn_continues_one_session_per_story_with_the_spec_profile(
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(book_nodes, "play_tool", _Checks(1, 0))
    agent = _Agent()

    drive_flow(Spec(work=work(), turn_minutes=7), env(), agent)

    first, second = agent.kwargs
    assert first["session_chain"] == second["session_chain"] == f"spec:{STORY}"
    assert agent.nodes[0].agent == owner_profile("spec")
    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 420.0


def test_a_failing_check_reaches_the_second_turn_with_the_gate_notes(
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(book_nodes, "play_tool", _Checks(1, 0))
    agent = _Agent()

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result.status == "passed", result
    assert len(agent.calls) == 2, agent.calls
    report = agent.author_args()[1]["report"]
    assert "`ostler book check services.api --before-build` exited 1" in report and "claim unreadable" in report, report


def test_three_failing_checks_fire_the_churn_gate_and_the_answer_re_enters_write(
    booked: _Checks,
    resolve: ResolveStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(book_nodes, "play_tool", _Checks(1, 1, 1, 0))
    agent = _Agent()

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result.status == "passed", result
    assert len(agent.calls) == 4, agent.calls
    (asked,) = resolve.asked
    assert "write was entered 3 times" in asked.note and "claim unreadable" in asked.note, asked
    assert [turn["operator_context"] for turn in agent.author_args()] == ["", "", "", OPERATOR_ANSWER]


def test_a_blocked_turn_asks_resolve_and_the_next_turn_carries_the_answer(
    booked: _Checks,
    resolve: ResolveStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = _Agent(statuses=("blocked", "documented"))

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result.status == "passed", result
    (asked,) = resolve.asked
    assert asked.note == BLOCK_NOTE, asked
    assert [turn["operator_context"] for turn in agent.author_args()] == ["", OPERATOR_ANSWER]


def test_a_turn_cut_at_its_deadline_asks_resolve_and_the_next_turn_carries_the_answer(
    booked: _Checks,
    resolve: ResolveStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = _Agent(cut=1)

    result = drive_flow(Spec(work=work()), env(), agent)

    assert result.status == "passed", result
    (asked,) = resolve.asked
    assert "ran out of its 3 h" in asked.note, asked
    assert [turn["operator_context"] for turn in agent.author_args()] == ["", OPERATOR_ANSWER]


class _Twice(Workflow):
    work: Work

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    def start(self) -> Done:
        first = self.handoff(Spec, work=self.work)
        second = self.handoff(Spec, work=self.work)
        return Done([first.status, second.status])


def test_a_second_handoff_starts_with_a_fresh_count(
    booked: _Checks,
    resolve: ResolveStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(book_nodes, "play_tool", _Checks(1, 1, 0, 1, 1, 0))
    agent = _Agent()

    result = drive_flow(_Twice(work=work()), env(), agent)

    assert result == ["passed", "passed"], result
    assert len(agent.calls) == 6, agent.calls
    assert resolve.asked == [], resolve.asked


def test_found_cases_reach_every_turn_apart_from_the_gate_report(
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(book_nodes, "play_tool", _Checks(1, 0))
    agent = _Agent()

    drive_flow(Spec(work=work().facing([CASE])), env(), agent)

    first, second = agent.author_args()
    assert first["cases"] == second["cases"] == f"- {CASE}", first
    assert first["report"] == "", first
    assert "claim unreadable" in second["report"] and CASE not in second["report"], second


def test_a_second_pass_keeps_the_book_paths_of_the_first(
    docs: Path,
    booked: _Checks,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
) -> None:
    agent = _Agent(page=True)
    drive_flow(Spec(work=work()), env(), agent)

    class _Other(_Agent):
        def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
            write(docs / "services" / "api" / "journeys" / "y.py", "JOURNEY = 2\n")
            return super().__call__(node, ctx, *args, **kwargs)

    drive_flow(Spec(work=work().facing([CASE])), env(), _Other())

    paths = story_folder.spec_book_paths(agent.author_args()[0]["spec_dir"])
    assert set(paths) == {"services/api/journeys/x.py", "services/api/journeys/y.py"}, paths
