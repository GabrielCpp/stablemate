"""The book lane: coverage, the seat's turn, the plays of the book tool and where each verdict goes."""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal
from unittest.mock import patch

import pytest
from _epics import epics_root
from _books import SHARED_FILES, TODO_BOOK, import_shared, write_todo_book
from _workspace import Workspace, cut_run_worktrees
from ostler.book.index import cache_path
from workhorse import otel
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.failure import TurnDeadlineExceeded
from workhorse.templates import render

from workhorse_workflows.coder.book_qa import flow as book_flow
from workhorse_workflows.coder.book_qa import nodes as book_nodes
from workhorse_workflows.coder.book_qa.flow import BookQa
from workhorse_workflows.coder.shared import qa_owner, roles
from workhorse_workflows.coder.shared.owner import MAX_LAPS
from workhorse_workflows.coder.shared.schemas.qa import StackStatus, StackTarget, StackTornDown
from workhorse_workflows.coder.shared.worktree import digest

STORY = "STORY-1"
EPIC = "EPIC-1"
LEASE = "lease-1"

EPIC_MD = "---\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n### STORY-1\n\n- title: Story One\n"

STORY_MD = """---
id: STORY-1
type: story
services: [api]
---

# Story One

## Dependencies

(none)

## Fixtures

(none)

## Context

Users need a thing.

## Acceptance Criteria

- the thing exists

## Non-Functional Acceptance Criteria

- the thing is fast

## Technical Notes

- the thing is a function

## Implementation Status

- **Status**: Done
"""

FINDING: dict[str, str] = {
    "id": "list-drops-token",
    "target": "acme/services/api:1",
    "issue": "the list drops the share token: ListX answered 200 with no token",
    "repair": "keep the token when the list is built",
}

CALLS = [{"service": "api", "calls": ["ListX", "BuildX"]}]

REVIEWED: dict[str, Any] = {
    "verdicts": [
        {"criterion": 1, "verdict": "played", "evidence": "journey Share a list"},
        {"criterion": 2, "verdict": "tested", "evidence": "tests/test_speed.py::test_fast"},
    ]
}


class _Parked(Exception):
    """Raised by the patched `wait_for_answer` to stop a run right at its `Await`."""


def _parked_at(seen: list[str]) -> Callable[..., None]:
    def stop(path: Path, **kwargs: Any) -> None:
        seen.append(path.read_text(encoding="utf-8"))
        raise _Parked

    return stop


def _spec_dir() -> Path:
    return core_config.resolve_artifacts_dir() / "specs" / STORY


MODULE_CALLS = {
    "services.api": ["ListX", "BuildX"],
    "services.api.api": ["ListX", "BuildX"],
    "services.api.http": ["ListX"],
    "services.api.web": ["BuildX"],
    "services.web": ["ShowHome"],
}


def affected_report(plan: str = "partial", **fields: Any) -> dict[str, Any]:
    """The JSON `ostler book affected` writes, with the fields a test names over a quiet default."""
    report: dict[str, Any] = {
        "plan": plan,
        "whole": plan == "whole",
        "reason": "",
        "only": [],
        "by_journey": [],
        "uncovered": [],
        "diff": {"app_files": 1, "book_files": 0, "not_computed": {"count": 0, "paths": []}},
    }
    return report | fields


class _Book:
    """`ostler book`, scripted at the process edge: the exit code each verb answers with, in order."""

    def __init__(
        self,
        check: tuple[int, ...] = (0,),
        run: tuple[int, ...] = (0,),
        verified: tuple[int, ...] = (0,),
        changed: dict[str, str] | None = None,
        stamped: tuple[str, ...] = (),
        pending: dict[str, str] | None = None,
        unverified: tuple[str, ...] = (),
        affected: tuple[int, ...] = (0,),
        plans: dict[str, dict[str, Any]] | None = None,
        hang: bool = False,
        hangs: tuple[int, ...] = (),
        on_run: Callable[[], None] | None = None,
        outside: tuple[str, ...] = (),
        reports: dict[int, str] | None = None,
    ) -> None:
        self.script = {"check": check, "run": run, "verified": verified, "affected": affected, "cells": (0,), "missing": (0,)}
        self.plans, self.reports = plans or {}, reports or {}
        self.hang = hang
        self.hangs = hangs
        self.on_run = on_run
        self.outside = outside
        self.timeouts: list[float | None] = []
        self.argv: dict[str, list[list[str]]] = {"check": [], "run": [], "verified": [], "stale": [], "affected": [], "index": [], "cells": [], "missing": []}
        self.cwds: list[Any] = []
        self.run_cwds: list[Any] = []
        self.changed = changed or {}
        self.stamped = set(stamped)
        self.pending = pending or {}
        self.unverified = set(unverified)

    def __call__(
        self,
        argv: list[str],
        cwd: Any = None,
        *,
        check: bool = False,
        logger: Any = None,
        env: Any = None,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        verb = argv[argv.index("ostler.book") + 1]
        self.argv[verb].append(argv)
        self.cwds.append(cwd)
        if verb == "stale":
            return self._stale(argv)
        if verb == "index":
            kept = Path(cache_path(str(Path(cwd) / Path(*argv[argv.index("index") + 1].split(".")))))
            kept.touch()
            return subprocess.CompletedProcess(argv, 0, f"{kept}: unchanged\n", "")
        if verb == "run":
            self.run_cwds.append(cwd)
            self.timeouts.append(timeout)
            if self.on_run:
                self.on_run()
            if self.hang or len(self.argv["run"]) in self.hangs:
                raise subprocess.TimeoutExpired(argv, timeout or 0, output="half a report\n", stderr="")
            if (text := self.reports.get(len(self.argv["run"]))) is not None:
                (out := Path(argv[argv.index("--out") + 1])).mkdir(parents=True, exist_ok=True)
                (out / "report.md").write_text(text, encoding="utf-8")
        codes = self.script[verb]
        code = codes[min(len(self.argv[verb]), len(codes)) - 1]
        if verb == "affected" and argv[argv.index("affected") + 1] in self.outside:
            return subprocess.CompletedProcess(argv, 0, "the book describes an outside system, nothing to select\n", "")
        if verb == "affected":
            self._affected(argv, code)
        if verb == "verified" and code == 0:
            self.stamped.add(argv[argv.index("verified") + 1])
        return subprocess.CompletedProcess(argv, code, f"{verb} said exit {code}\n", "")

    def _affected(self, argv: list[str], code: int) -> None:
        module = argv[argv.index("affected") + 1]
        if code == 2:
            return
        report = self.plans.get(module) or affected_report(only=MODULE_CALLS.get(module, []))
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{module.split('.')[1]}-affected.json").write_text(json.dumps(report), encoding="utf-8")

    def _stale(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        module = argv[argv.index("stale") + 1]
        if "--since" in argv:
            report = self.changed.get(module, "")
            code = 1 if report else 0
            return subprocess.CompletedProcess(argv, code, f"since {argv[argv.index('--since') + 1]}, app at head\n{report}", "")
        if module in self.unverified:
            return subprocess.CompletedProcess(argv, 2, "not verified: write the commit with 'verified'\n", "")
        report = "" if module in self.stamped else self.pending.get(module, self.changed.get(module, ""))
        return subprocess.CompletedProcess(argv, 1 if report else 0, f"verified at abc1234, app at def5678\n{report}", "")


class _Stack:
    """The stack nodes, replaced, with the calls each one received."""

    def __init__(self) -> None:
        self.ensured = 0
        self.released = 0
        self.targets = 0
        self.services: list[str] = []
        self.held: list[str] = []
        self.ready: Literal["yes", "no", "unneeded"] = "yes"

    def install(self, monkeypatch: pytest.MonkeyPatch) -> _Stack:
        def stack_target(logger: Any, story: str = "", lease: str = "", repo_dir: str = "", services: list[str] | None = None) -> StackTarget:
            self.targets += 1
            self.services = list(services or [])
            return StackTarget(near="api", lease=lease)

        def ensure_stack(
            logger: Any, repo_dir: str = "", near: str = "", lease: str = ""
        ) -> StackStatus:
            self.ensured += 1
            return StackStatus(ready=self.ready, failed_step="serve")

        def hold_copy(logger: Any, repo_dir: str = "", lease: str = "") -> bool:
            self.held.append(lease)
            return True

        def release_copy(
            logger: Any, repo_dir: str = "", near: str = "", lease: str = ""
        ) -> StackTornDown:
            self.released += 1
            return StackTornDown(torn_down="yes")

        for fn in (stack_target, ensure_stack, hold_copy, release_copy):
            original = getattr(qa_owner, fn.__name__)
            setattr(fn, NODE_ATTR, replace(node_spec(original), fn=fn))
            for module in (book_flow, qa_owner):
                if hasattr(module, fn.__name__):
                    monkeypatch.setattr(module, fn.__name__, fn)
        return self


class _Agent:
    """The book seat's turn, scripted: one reply per turn, and the files it leaves in the repo."""

    def __init__(
        self,
        repo: Path,
        *replies: dict[str, Any],
        stray: str = "",
        touch: str = "journeys/added.py",
        cut: bool = False,
        reviews: tuple[dict[str, Any], ...] = (REVIEWED,),
        review_cut: bool = False,
        on_review: Callable[[], None] | None = None,
        folder: str = "services/api",
    ) -> None:
        self.folder = folder
        self.cut = cut
        self.reviews = reviews
        self.review_cut = review_cut
        self.on_review = on_review
        self.review_args: list[dict[str, Any]] = []
        self.review_nodes: list[Any] = []
        self.review_kwargs: list[dict[str, Any]] = []
        self.nodes: list[Any] = []
        self.kwargs: list[dict[str, Any]] = []
        self.repo = repo
        self.touch = touch
        self.replies = replies or ({"status": "passed", "calls": CALLS},)
        self.stray = stray
        self.args: list[dict[str, Any]] = []
        self.calls: list[str] = []

    def _review(self, node: Any, ctx: Any, kwargs: dict[str, Any]) -> Any:
        self.review_args.append(ctx.as_dict())
        self.review_nodes.append(node)
        self.review_kwargs.append(kwargs)
        if self.on_review:
            self.on_review()
        if self.review_cut:
            self.review_cut = False
            raise TurnDeadlineExceeded("qa-review", node.deadline, node.deadline + 1.0)
        reply = self.reviews[min(len(self.review_args), len(self.reviews)) - 1]
        return f"(scripted) {node.prompt}", {"notes": "reviewed", **reply}

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        if stem == "qa-review":
            return self._review(node, ctx, kwargs)
        self.args.append(ctx.as_dict())
        assert stem == "qa-book", f"unexpected agent turn: {stem}"
        self.calls.append(stem)
        self.nodes.append(node)
        self.kwargs.append(kwargs)
        if self.cut:
            self.cut = False
            raise TurnDeadlineExceeded(stem, node.deadline, node.deadline + 1.0)
        nth = self.calls.count(stem)
        reply = self.replies[min(nth, len(self.replies)) - 1]
        book = self.repo / self.folder / self.touch
        book.parent.mkdir(parents=True, exist_ok=True)
        book.write_text(f"# turn {nth}\n", encoding="utf-8")
        (_spec_dir() / "qa-coverage.md").write_text("# coverage\n", encoding="utf-8")
        if self.stray:
            (self.repo / self.stray).write_text("edited\n", encoding="utf-8")
        return f"(scripted) {node.prompt}", {"notes": f"turn {nth}", **reply}

    def counts(self) -> Counter[str]:
        return Counter(self.calls)


@pytest.fixture
def lane(
    repo: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """A repo with one story that lists `api`, and an executable book for `api` committed under `services/`."""
    write(epics_root() / EPIC / "epic.md", EPIC_MD)
    write(epics_root() / EPIC / "stories" / STORY / "story.md", STORY_MD)
    write(_spec_dir() / "plan-context.json", json.dumps({"story": STORY, "services": []}))
    write(repo / "services" / "api" / "service.py", "# the api book\n")
    write(repo / "services" / "api" / "records.py", "# base\n")
    write(repo / "services" / "api" / "journeys" / "existing.py", "# base\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: add the api book")
    return repo


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch) -> Callable[..., _Book]:
    from workhorse_workflows.kit import book_files
    def install(**kwargs: Any) -> _Book:
        scripted = _Book(**kwargs)
        monkeypatch.setattr(book_nodes, "run_tool", scripted)
        monkeypatch.setattr(book_files, "outside_paths", lambda root, module: ())
        return scripted
    return install


@pytest.fixture
def stack(monkeypatch: pytest.MonkeyPatch) -> _Stack:
    return _Stack().install(monkeypatch)


def _flow(book_base_play: bool = False, **kwargs: Any) -> BookQa:
    return BookQa(story=STORY, operator_mode="human", book_base_play=book_base_play, **kwargs)

def _commits(repo: Path, git: Callable[..., subprocess.CompletedProcess[str]]) -> list[str]:
    return git(repo, "log", "--format=%s%n%b%x00").stdout.split("\0")[:-1]


def test_a_story_with_no_covered_service_passes_with_no_seat_and_no_stack(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A service whose `service.py` is absent is not covered, so the lane must cost nothing there."""
    (lane / "services" / "api" / "service.py").unlink()
    git(lane, "commit", "-qam", "chore: drop the api book")
    scripted = book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert (result.status, result.findings) == ("passed", [])
    assert agent.calls == [], agent.calls
    assert (stack.targets, stack.ensured, stack.released) == (0, 0, 0)
    assert scripted.argv["check"] == [] and scripted.argv["run"] == []


def test_a_green_pass_plays_the_named_calls_records_them_and_lands_the_book(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The judgement plays what the seat named against the run's copy, and the seat's edit is committed under the story's footer."""
    scripted = book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert (result.status, result.findings) == ("passed", [])
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "ListX,BuildX", argv
    assert argv[argv.index("--copy") + 1] == stack_lease(argv), argv
    assert argv[argv.index("services.api") - 1] == "run", argv
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record == {"services": CALLS}, record
    landed = _commits(lane, git)[0]
    assert landed.startswith("test(acme): play ") and "Story: STORY-1" in landed, landed
    assert git(lane, "status", "--porcelain").stdout == ""
    assert stack.released == 1, stack.released
    assert stack.held == [stack_lease(argv)] * 2, stack.held


WEB_CHANGED = "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"

API_CHANGED = "## Changed files no element names\n- src/api.py (1 commits: abc1234)\n"

WEB_BEHIND = WEB_CHANGED + "\n## Changed files no element names\n- web/older.tsx (2 commits: 1111111, 2222222)\n"

BOTH_CALLS = [*CALLS, {"service": "web", "calls": ["ShowHome"]}]


def _add_web_book(lane: Path, git: Callable[..., subprocess.CompletedProcess[str]], write: Callable[[Path, str], Path]) -> None:
    write(lane / "services" / "web" / "service.py", "# the web book\n")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "chore: add the web book")


def _module_of(argv: list[str]) -> str:
    return next(arg for arg in argv if arg.startswith("services."))


def test_a_story_that_declares_one_service_and_whose_diff_touches_another_books_source_covers_both(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The story named `api`, its commits changed the source `web`'s book points at, and a book left behind is never verified."""
    _add_web_book(lane, git, write)
    base = git(lane, "rev-parse", "HEAD").stdout.strip()
    scripted = book(changed={"services.web": WEB_CHANGED})
    agent = _Agent(lane, {"status": "passed", "calls": BOTH_CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.args[0]["services"] == ["api", "web"], agent.args[0]["services"]
    assert [_module_of(argv) for argv in scripted.argv["check"]] == ["services.api", "services.web"]
    assert {argv[argv.index("--since") + 1] for argv in scripted.argv["stale"] if "--since" in argv} == {base}
    assert stack.services == ["api", "web"], stack.services


def test_a_story_whose_diff_touches_no_book_source_covers_only_its_declared_services_with_a_book(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A book no commit of the story reached stays out of the lane, so it costs no check and no play."""
    _add_web_book(lane, git, write)
    scripted = book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.args[0]["services"] == ["api"], agent.args[0]["services"]
    assert [_module_of(argv) for argv in scripted.argv["check"]] == ["services.api"]


def test_a_declared_service_with_no_book_is_left_out(
    lane: Path,
    book: Callable[..., _Book],
    logger: logging.Logger,
) -> None:
    """The lane cannot judge a service that has no executable book."""
    book()

    covered = book_nodes.covered_services(logger, ["api", "ghost"], repo_dir=str(lane))

    assert covered.services == ["api"], covered


def test_a_book_current_at_the_story_base_is_stamped_verified_after_a_pass(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The story's commits are all that the book awaited, so the judged commit is the one to record."""
    _add_web_book(lane, git, write)
    scripted = book(changed={"services.api": API_CHANGED, "services.web": WEB_CHANGED})
    agent = _Agent(lane, {"status": "passed", "calls": BOTH_CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert [_module_of(argv) for argv in scripted.argv["verified"]] == ["services.api", "services.web"]


def test_the_stamp_reads_the_storys_commits_when_they_carry_the_trailer(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    write(lane / "src" / "x.py", "x = 1\n")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "feat: x\n\nStory: STORY-1")
    scripted = book(changed={"services.api": API_CHANGED})

    drive_flow(_flow(), env(), _Agent(lane))

    argv = scripted.argv["verified"][0]
    assert argv[argv.index("--story") + 1] == "STORY-1", argv


def test_the_stamp_reads_the_range_when_no_commit_carries_the_trailer(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(changed={"services.api": API_CHANGED})

    drive_flow(_flow(), env(), _Agent(lane))

    assert scripted.argv["verified"], scripted.argv
    assert all("--story" not in argv for argv in scripted.argv["verified"]), scripted.argv["verified"]


def test_the_book_lane_stamps_nothing_after_a_red_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A stamp over a book that did not pass would hide the next catch-up from what is wrong."""
    scripted = book(run=(1,))
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), _Agent(lane))

    assert scripted.argv["verified"] == []


def test_the_book_lane_stamps_nothing_while_the_seat_reports_a_finding(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The developer changes the app after a finding, so the commit judged now is not the one to record."""
    scripted = book()
    agent = _Agent(lane, {"status": "findings", "findings": [FINDING], "calls": CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert scripted.argv["verified"] == []


def test_a_refusal_on_the_storys_own_unnamed_file_goes_back_to_the_seat(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """`verified` refuses while a changed file is named by no element, and the seat is the one who names it."""
    scripted = book(verified=(1, 0), changed={"services.api": API_CHANGED})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 2}, agent.counts()
    assert "verified said exit 1" in agent.args[1]["report"], agent.args[1]["report"]
    assert len(scripted.argv["verified"]) == 2


def test_a_book_behind_before_the_story_is_not_stamped_and_sends_no_lap(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """Changes from other people's commits are the catch-up flow's to judge, so the stamp stays where it was."""
    _add_web_book(lane, git, write)
    scripted = book(
        changed={"services.api": API_CHANGED, "services.web": WEB_CHANGED},
        pending={"services.web": WEB_BEHIND},
    )
    agent = _Agent(lane, {"status": "passed", "calls": BOTH_CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert [_module_of(argv) for argv in scripted.argv["verified"]] == ["services.api"]


def test_a_book_with_no_verified_commit_is_not_stamped(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A first book belongs to the book-writing flow."""
    _add_web_book(lane, git, write)
    scripted = book(
        changed={"services.api": API_CHANGED, "services.web": WEB_CHANGED},
        unverified=("services.web",),
    )
    agent = _Agent(lane, {"status": "passed", "calls": BOTH_CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert [_module_of(argv) for argv in scripted.argv["verified"]] == ["services.api"]


def test_a_resumed_lane_that_already_stamped_does_not_stamp_again(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A book current at the app's HEAD owes no second stamp, so the replay lands no second commit for it."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS}))
    scripted = book(stamped=("services.api",), changed={"services.api": API_CHANGED})

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    assert scripted.argv["verified"] == []


def test_the_claims_the_seat_could_not_state_are_recorded_beside_its_calls(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The scenario lane reads the record to learn which claims the book left to it."""
    book()
    unreached = ["no request reaches the report service"]
    agent = _Agent(lane, {"status": "passed", "calls": CALLS, "unreached": unreached})

    drive_flow(_flow(), env(), agent)

    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record == {"services": CALLS, "unreached": unreached}, record


def stack_lease(argv: list[str]) -> str:
    return argv[argv.index("--copy") + 1]


def test_a_finding_beside_a_green_run_goes_back_to_the_developer_and_the_book_still_lands(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A declared defect makes the run green by design, so only the finding can stop the story passing."""
    book()
    agent = _Agent(lane, {"status": "findings", "findings": [FINDING], "calls": CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert [f.id for f in result.findings] == ["list-drops-token"], result.findings
    assert "Story: STORY-1" in _commits(lane, git)[0]
    assert stack.released == 1


def test_a_findings_verdict_that_lists_no_finding_goes_back_to_the_seat(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """An empty list would pass the story over a defect the seat said it found."""
    book()
    agent = _Agent(lane, {"status": "findings", "calls": CALLS}, {"status": "passed", "calls": CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert "listed none" in agent.args[1]["report"], agent.args[1]["report"]


def test_a_red_run_with_no_finding_goes_back_to_the_seat_with_the_output(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A disagreement the seat did not turn into a finding is the seat's to repair, never a developer finding."""
    scripted = book(run=(1, 0))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 2}, agent.counts()
    assert agent.args[0]["report"] == ""
    assert "run said exit 1" in agent.args[1]["report"], agent.args[1]["report"]
    assert len(scripted.argv["run"]) == 2


def test_a_red_check_goes_back_to_the_seat_before_any_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A book that does not build cannot be played, so the run must not reach the stack with it."""
    scripted = book(check=(2, 0))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert "check said exit 2" in agent.args[1]["report"], agent.args[1]["report"]
    assert len(scripted.argv["run"]) == 1


def test_a_run_that_stays_red_parks_at_the_operator_after_the_lap_budget(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A workflow never gives up: a spent repair budget is an `Await`, not a failure."""
    book(run=(1,))
    agent = _Agent(lane)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.counts() == {"qa-book": MAX_LAPS + 1}, agent.counts()
    assert len(seen) == 1 and "repair turn(s)" in seen[0] and "run said exit 1" in seen[0], seen


def _answers(seen: list[str]) -> Callable[..., None]:
    def answered(path: Path, **kwargs: Any) -> None:
        seen.append(path.read_text(encoding="utf-8"))
        path.write_text("STATUS: ANSWERED\n\nKeep the covered services as they are.\n", encoding="utf-8")

    return answered


def test_a_book_turn_cut_at_its_deadline_parks_and_resumes_on_the_same_session(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, cut=True)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _answers(seen)):
        result = drive_flow(BookQa(story=STORY, operator_mode="auto"), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 2}, agent.counts()
    (gate,) = seen
    assert "The book turn ran out of its 3 h" in gate, gate
    assert "Its session is kept" in gate, gate
    first, second = agent.kwargs
    assert first["session_chain"] == second["session_chain"] != ""
    assert second["resume_session"] is True
    assert "Keep the covered services" in str(agent.args[1]["operator_context"]), agent.args[1]
    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 10800.0


def test_turn_minutes_sets_the_owner_deadline(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane)

    drive_flow(_flow(turn_minutes=7), env(), agent)

    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 420.0


def test_a_run_that_could_not_judge_asks_the_operator_and_spends_no_second_turn(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """Exit 3 says nothing about the story, so it is never a finding and never a lap."""
    scripted = book(run=(3,))
    agent = _Agent(lane)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert len(scripted.argv["run"]) == 1
    assert len(seen) == 1 and "the QA environment" in seen[0] and "run said exit 3" in seen[0], seen


def test_a_stack_that_did_not_come_up_asks_the_operator_before_the_seat_starts(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The seat cannot repair a stack, so it must not be paid for a turn on one."""
    stack.ready = "no"
    book()
    agent = _Agent(lane)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.calls == [], agent.calls
    assert "the QA environment" in seen[0] and "`serve`" in seen[0], seen


def test_the_lane_passes_the_storys_services_to_the_stack_target(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The stack target picks a book by the services the story names, so the lane must hand them over."""
    book()

    drive_flow(_flow(), env(), _Agent(lane))

    assert stack.services == ["api"], stack.services


def test_a_second_visit_replays_the_recorded_calls_with_no_seat(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """After a developer fix the same calls are the exam, and a model turn buys nothing while they pass."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS}))
    scripted = book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "ListX,BuildX", argv


def test_a_replay_keeps_the_recorded_unreached_claims(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A replay with no seat turn must not lose the claims the book never stated."""
    unreached = ["no request reaches the report service"]
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS, "unreached": unreached}))
    book()
    agent = _Agent(lane)

    drive_flow(_flow(), env(), agent)

    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record == {"services": CALLS, "unreached": unreached}, record
    assert agent.calls == [], agent.calls


def test_a_recorded_finding_goes_to_the_seat_to_be_judged_again(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A replay cannot tell a fixed defect from a standing one, so the seat judges each earlier finding again."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS, "findings": [FINDING]}))
    book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    report = agent.args[0]["report"]
    assert report.startswith("Check: the findings of the earlier pass"), report
    assert FINDING["id"] in report and FINDING["issue"] in report, report
    assert agent.review_args, "the end review did not run"
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert "findings" not in record, record


def test_a_recorded_finding_the_seat_reports_again_goes_back_to_the_developer(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A finding the app still fails stays on the record and goes back to the developer."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS, "findings": [FINDING]}))
    book()
    agent = _Agent(lane, {"status": "findings", "findings": [FINDING], "calls": CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert [f.id for f in result.findings] == ["list-drops-token"], result.findings
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in record["findings"]] == ["list-drops-token"], record


def test_a_record_with_no_finding_is_still_replayed_with_no_seat(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A recorded pass with no finding keeps its replay."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS}))
    book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls


def test_a_red_replay_goes_to_the_seat_with_the_output_as_its_report(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A fix that moved the app's answer leaves the book stale, and the seat is the one who restates it."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS}))
    book(run=(1, 0))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert "run said exit 1" in agent.args[0]["report"], agent.args[0]["report"]


def test_a_product_edit_outside_the_book_is_refused_and_sent_back_unlanded(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The seat edits the book only, so a changed product path must not ride into the story's commit."""
    book()
    agent = _Agent(lane, stray="README.md")

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert "`README.md`" in agent.args[1]["report"], agent.args[1]["report"]
    assert not any("play " in c for c in _commits(lane, git)), _commits(lane, git)
    assert not (_spec_dir() / "book-qa.json").exists()


WORKSPACE_BOOK = "services/api/api"
WORKSPACE_SHARED = ("services/api/shared/accounts.py", "services/api/shared/answers.py")


def _import_shared_in_namespace(root: Path) -> None:
    book = root / WORKSPACE_BOOK
    book.mkdir(parents=True, exist_ok=True)
    (book / "service.py").write_text("from ..shared.accounts import ACCOUNTS\nfrom ..shared.answers import ANSWER\n", encoding="utf-8")
    for rel in WORKSPACE_SHARED:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("ACCOUNTS = ANSWER = 1\n", encoding="utf-8")


@pytest.fixture
def workspace_lane(
    workspace: Workspace,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
) -> Workspace:
    """A workspace whose artifacts repo holds one story that lists `api` and the committed book of `api`."""
    write(epics_root() / EPIC / "epic.md", EPIC_MD)
    write(epics_root() / EPIC / "stories" / STORY / "story.md", STORY_MD)
    write(_spec_dir() / "plan-context.json", json.dumps({"story": STORY, "services": []}))
    write(workspace.artifacts / "services" / "api" / "api" / "service.py", "# the api book\n")
    write(workspace.artifacts / "services" / "api" / "api" / "journeys" / "existing.py", "# base\n")
    git(workspace.artifacts, "add", "-A")
    git(workspace.artifacts, "commit", "-qm", "chore: add the api book")
    return workspace


def test_in_a_workspace_the_lane_finds_the_book_in_the_artifacts_folder(workspace_lane: Workspace) -> None:
    covered = book_nodes.covered_services(
        logging.getLogger("test"), ["api"], repo_dir=str(workspace_lane.api)
    )

    assert covered.services == ["api"]


def test_in_a_workspace_the_book_plays_from_the_artifacts_folder(
    workspace_lane: Workspace,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book()

    result = drive_flow(_flow(), env(), _Agent(workspace_lane.artifacts, folder=WORKSPACE_BOOK))

    assert result.status == "passed", result
    assert scripted.cwds and {Path(cwd) for cwd in scripted.cwds if cwd not in scripted.run_cwds} == {workspace_lane.artifacts}
    assert {Path(cwd) for cwd in scripted.run_cwds} == {workspace_lane.api}
    [argv] = scripted.argv["check"][:1]
    assert argv[argv.index("--app") + 1] == str(workspace_lane.api), argv


def test_in_a_workspace_the_book_change_commits_in_the_artifacts_repo(
    workspace_lane: Workspace,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api_head = git(workspace_lane.api, "rev-parse", "HEAD").stdout
    book()

    drive_flow(_flow(), env(), _Agent(workspace_lane.artifacts, folder=WORKSPACE_BOOK))

    landed = git(workspace_lane.artifacts, "show", "--name-only", "--format=%s", "HEAD").stdout
    assert landed.startswith("test("), landed
    assert "services/api/api/journeys/added.py" in landed, landed
    assert git(workspace_lane.api, "rev-parse", "HEAD").stdout == api_head


def test_in_a_workspace_a_code_edit_by_the_book_seat_is_refused(
    workspace_lane: Workspace,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(workspace_lane.artifacts, folder=WORKSPACE_BOOK, stray=str(workspace_lane.api / "app.py"))

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert "`app.py`" in agent.args[1]["report"], agent.args[1]["report"]
    assert not any("play " in c for c in _commits(workspace_lane.artifacts, git))


@pytest.fixture
def run_trees(
    workspace_lane: Workspace,
    tmp_path: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> Workspace:
    """The workspace's run worktrees on one branch, with the test standing in the api one."""
    trees = cut_run_worktrees(workspace_lane, tmp_path / "trees", "run/coder-t", git)
    monkeypatch.chdir(trees.api)
    return trees


def test_in_a_worktree_run_the_book_plays_from_the_artifacts_worktree(
    run_trees: Workspace,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book()

    result = drive_flow(_flow(), env(), _Agent(run_trees.artifacts, folder=WORKSPACE_BOOK))

    assert result.status == "passed", result
    assert scripted.cwds and {Path(cwd) for cwd in scripted.cwds if cwd not in scripted.run_cwds} == {run_trees.artifacts}
    assert {Path(cwd) for cwd in scripted.run_cwds} == {run_trees.api}
    [argv] = scripted.argv["check"][:1]
    assert argv[argv.index("--app") + 1] == str(run_trees.api), argv


def test_in_a_worktree_run_the_book_change_commits_on_the_run_branch_of_the_artifacts_worktree(
    workspace_lane: Workspace,
    run_trees: Workspace,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    main_head = git(workspace_lane.artifacts, "rev-parse", "HEAD").stdout
    book()

    drive_flow(_flow(), env(), _Agent(run_trees.artifacts, folder=WORKSPACE_BOOK))

    assert git(workspace_lane.artifacts, "rev-parse", "HEAD").stdout == main_head
    landed = git(run_trees.artifacts, "show", "--name-only", "--format=%s", "HEAD").stdout
    assert landed.startswith("test("), landed
    assert "services/api/api/journeys/added.py" in landed, landed


def test_in_a_worktree_run_a_book_path_outside_the_covered_services_is_not_a_stray_code_edit(
    run_trees: Workspace,
    write: Callable[[Path, str], Path],
) -> None:
    write(run_trees.artifacts / "services" / "api" / "other" / "x.py", "x\n")
    write(run_trees.artifacts / "services" / "api" / "api" / "journeys" / "added.py", "y\n")

    result = book_nodes.commit_service_book(
        logging.getLogger("test"), ["api"], repo_dir=str(run_trees.api)
    )

    assert result.refused == "", result.refused
    assert result.committed


def test_a_monorepo_book_commit_takes_the_files_it_imports_and_no_compiled_file(
    lane: Path, git: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    import_shared(lane, "api")

    result = book_nodes.commit_service_book(logging.getLogger("test"), ["api"], repo_dir=str(lane))

    assert result.refused == "", result.refused
    assert result.committed
    landed = git(lane, "show", "--name-only", "--format=", "HEAD").stdout.split()
    assert sorted(landed) == sorted([*SHARED_FILES, "services/api/service.py"])
    assert "pyc" not in git(lane, "ls-files").stdout


def test_in_a_workspace_the_book_commit_takes_the_files_it_imports_and_no_compiled_file(
    workspace_lane: Workspace, git: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    _import_shared_in_namespace(workspace_lane.artifacts)

    result = book_nodes.commit_service_book(logging.getLogger("test"), ["api"], repo_dir=str(workspace_lane.api))

    assert result.refused == "", result.refused
    landed = git(workspace_lane.artifacts, "show", "--name-only", "--format=", "HEAD").stdout.split()
    assert sorted(landed) == sorted([*WORKSPACE_SHARED, "services/api/api/service.py"])
    assert "pyc" not in git(workspace_lane.artifacts, "ls-files").stdout


def test_an_imported_file_the_commit_leaves_untracked_is_refused_with_its_path(
    workspace_lane: Workspace, git: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    root = workspace_lane.artifacts
    _import_shared_in_namespace(root)
    kept = [f"{rel}\0{digest(root, rel)}" for rel in WORKSPACE_SHARED]

    result = book_nodes.commit_service_book(
        logging.getLogger("test"), ["api"], preexisting=kept, repo_dir=str(workspace_lane.api)
    )

    assert result.committed
    for rel in WORKSPACE_SHARED:
        assert f"- `{rel}`" in result.refused, result.refused


def test_a_refused_book_commit_is_logged_with_each_path_and_sent_to_the_seat(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    book()
    agent = _Agent(lane, stray="README.md")

    with caplog.at_level(logging.WARNING), patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    logged = [record.getMessage() for record in caplog.records if "the book commit was refused" in record.getMessage()]
    assert logged and all("`README.md`" in line for line in logged), caplog.text
    assert "`README.md`" in agent.args[1]["report"], agent.args[1]["report"]


def test_a_book_root_with_no_git_lands_nothing_and_does_not_raise(
    workspace_lane: Workspace, tmp_path: Path
) -> None:
    shutil.rmtree(workspace_lane.artifacts / ".git")
    (workspace_lane.artifacts / "services" / "api" / "api" / "journeys" / "added.py").write_text("x\n", encoding="utf-8")

    result = book_nodes.commit_service_book(
        logging.getLogger("test"), ["api"], repo_dir=str(workspace_lane.api)
    )

    assert result.committed is False and result.refused == ""


def test_a_book_pointer_to_a_missing_file_fails_the_check(repo: Path) -> None:
    write_todo_book(repo)

    played = book_nodes.book_check(logging.getLogger("test"), "api", repo_dir=str(repo))

    assert played.exit_code != 0
    assert "does not exist under" in played.output


def test_a_book_pointer_to_a_missing_file_fails_the_spec_gate(repo: Path) -> None:
    write_todo_book(repo)

    gate = book_nodes.verify_book_spec(
        logging.getLogger("test"), ["api"], "documented", repo_dir=str(repo)
    )

    assert gate.status == "invalid"
    assert "does not exist under" in gate.notes


def test_a_book_whose_pointers_exist_passes_the_check(repo: Path) -> None:
    write_todo_book(repo)
    shutil.copy(TODO_BOOK / "app.py", repo / "app.py")

    played = book_nodes.book_check(logging.getLogger("test"), "api", repo_dir=str(repo))

    assert played.exit_code == 0, played.output


def _played_whole(argv: list[str]) -> bool:
    return "--only" not in argv


def test_a_pass_that_changed_only_a_new_journey_and_the_index_plays_the_named_calls(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A new journey states one claim nothing else reads, so the named calls judge it."""
    write(lane / "services" / "api" / "index.tsv", "refreshed\n")
    write(lane / "services" / "api" / "decisions" / "why.md", "why\n")
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane, touch="journeys/new.py"))

    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "ListX,BuildX", argv


@pytest.mark.parametrize("touch", ["model/records.py", "journeys/existing.py", "records.py"])
def test_a_pass_that_changed_a_shared_part_plays_the_selection_and_owes_the_rest(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    touch: str,
) -> None:
    """A model, fixture or existing journey edit can move a call the pass never named, and a story never plays the whole book."""
    scripted = book()

    result = drive_flow(_flow(), env(), _Agent(lane, touch=touch))

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "ListX,BuildX", argv
    assert argv[argv.index("--copy") + 1] == stack_lease(argv), argv
    assert f"- owed to the scheduled whole play: services/api/{touch}" in _plan_md()


def test_a_shared_edit_beside_a_new_journey_still_owes_the_shared_path(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """One shared path is owed, whatever else the pass added."""
    write(lane / "services" / "api" / "fixtures.py", "# new\n")
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane, touch="journeys/new.py"))

    assert not _played_whole(scripted.argv["run"][0]), scripted.argv["run"]
    assert "- owed to the scheduled whole play: services/api/fixtures.py" in _plan_md()


def test_the_limit_defaults_to_fifteen_minutes(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane))

    assert scripted.timeouts == [15 * 60]


def test_the_recorded_replay_stays_targeted_when_nothing_changed(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A replay has no seat turn and no change, so the whole book buys nothing."""
    write(_spec_dir() / "book-qa.json", json.dumps({"services": CALLS}))
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane))

    assert not _played_whole(scripted.argv["run"][0]), scripted.argv["run"]


def test_a_play_of_the_named_calls_registers_nothing(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The story's own calls go back to the seat, and a targeted play reaches no others."""
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane))

    [argv] = scripted.argv["run"]
    assert "--register-outside" not in argv and "--register" not in argv, argv


def test_the_register_is_a_record_no_play_reads_for_scope() -> None:
    assert book_nodes.shared_book_paths("services/api", {"services/api/UNDERSPECIFIED.md": True}) == []


def test_the_modules_of_a_namespaced_book_are_found_under_its_repository_folder(tmp_path: Path) -> None:
    for surface in ("http", "web"):
        (tmp_path / "services" / "acme" / "groom" / surface).mkdir(parents=True)
        (tmp_path / "services" / "acme" / "groom" / surface / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")
    (tmp_path / "services" / "acme" / "api").mkdir(parents=True)
    (tmp_path / "services" / "acme" / "api" / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")

    assert book_nodes.book_modules(tmp_path, "services.acme", "groom") == ("services.acme.groom.http", "services.acme.groom.web")
    assert book_nodes.book_modules(tmp_path, "services.acme", "api") == ("services.acme.api",)
    assert book_nodes.book_dir("services.acme", "api") == "services/acme/api"


def test_a_book_reads_no_surface_from_its_own_module() -> None:
    assert book_nodes._surface("services.acme.api", "services.acme.api") == ""  # pyright: ignore[reportPrivateUsage]
    assert book_nodes._surface("services.acme.groom.http", "services.acme.groom") == "http"  # pyright: ignore[reportPrivateUsage]


def test_the_seat_prompt_leaves_the_register_to_the_owner(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(roles.__file__).resolve().parent.parent

    text = render("book_qa/prompts/qa-book.md", {"_node_cwd": str(repo), "services": ["api"]}, coder)

    assert "UNDERSPECIFIED.md" in text
    assert "owner's list" in text


def test_the_shared_rule_names_what_a_play_reads() -> None:
    changed = {
        "services/api/journeys/new.py": True,
        "services/api/journeys/old.py": False,
        "services/api/index.tsv": False,
        "services/api/WALLS.md": True,
        "services/api/DISAGREEMENTS.md": False,
        "services/api/VERIFIED": False,
        "services/api/decisions/a.md": False,
        "services/api/model/records.py": True,
        "services/other/model/records.py": True,
    }

    shared = book_nodes.shared_book_paths("services/api", changed)

    assert shared == ["services/api/journeys/old.py", "services/api/model/records.py"], shared


def test_the_shared_rule_reads_each_surface_folder_as_a_book_of_its_own() -> None:
    changed = {
        "services/api/web/index.tsv": False,
        "services/api/web/journeys/new.py": True,
        "services/api/http/journeys/old.py": False,
        "services/api/http/service.py": False,
        "services/api/model/records.py": False,
    }

    shared = book_nodes.shared_book_paths("services/api", changed, frozenset({"http", "web"}))

    assert shared == [
        "services/api/http/journeys/old.py",
        "services/api/http/service.py",
        "services/api/model/records.py",
    ], shared


def _two_surfaces(
    repo: Path, git: Callable[..., subprocess.CompletedProcess[str]], write: Callable[[Path, str], Path]
) -> None:
    (repo / "services" / "api" / "service.py").unlink()
    for surface, kind, call in (("http", "endpoint", "ListX"), ("web", "interaction", "BuildX")):
        write(repo / "services" / "api" / surface / "service.py", f"# the api {surface} surface\n")
        write(Path(cache_path(str(repo / "services" / "api" / surface))), f"{kind}\t{call}\tx:{call}\td\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: split the api book by surface")


def test_a_book_with_two_surfaces_checks_each_and_plays_each_its_own_calls(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """Each surface is its own module, so a call is played only by the surface whose index lists it."""
    _two_surfaces(lane, git, write)
    scripted = book()

    result = drive_flow(_flow(), env(), _Agent(lane, touch="web/journeys/added.py"))

    assert result.status == "passed", result
    checked = [argv[argv.index("check") + 1] for argv in scripted.argv["check"]]
    assert checked[:2] == ["services.api.http", "services.api.web"], checked
    played = {argv[argv.index("run") + 1]: argv for argv in scripted.argv["run"]}
    assert sorted(played) == ["services.api.http", "services.api.web"], played
    assert played["services.api.http"][played["services.api.http"].index("--only") + 1] == "ListX"
    assert played["services.api.web"][played["services.api.web"].index("--only") + 1] == "BuildX"
    for module, argv in played.items():
        assert argv[argv.index("--out") + 1].endswith(f"/{module}"), argv


def test_a_shared_model_edit_plays_every_surface_its_calls_and_never_the_whole_book(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The model sits under every surface, so an edit there can move a call of any of them."""
    _two_surfaces(lane, git, write)
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane, touch="model/records.py"))

    played = {argv[argv.index("run") + 1]: argv for argv in scripted.argv["run"]}
    assert sorted(played) == ["services.api.http", "services.api.web"], played
    assert not any(_played_whole(argv) for argv in played.values()), played
    assert played["services.api.http"][played["services.api.http"].index("--only") + 1] == "ListX"
    assert played["services.api.web"][played["services.api.web"].index("--only") + 1] == "BuildX"
    assert all("--register-outside" not in argv for argv in played.values()), played


def test_the_seat_prompt_renders_the_restructure_step_and_the_narrowed_unreached_rule(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(roles.__file__).resolve().parent.parent

    text = render("book_qa/prompts/qa-book.md", {"_node_cwd": str(repo), "services": ["api"]}, coder)

    assert "Restructure when the book's shape is in the way" in text
    assert "not a contract" in text
    assert "`unreached` is only for a claim no call or backstage step can" in text
    assert "is not\n   `unreached`: restructure the book for it" in text


def _plan_md() -> str:
    return (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")


def test_the_plan_selects_the_calls_and_the_seats_own_are_not_played(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The seat writes the book and the diff picks what is played."""
    scripted = book(plans={"services.api": affected_report(only=["Picked"])})
    agent = _Agent(lane, {"status": "passed", "calls": [{"service": "api", "calls": ["Chosen"]}]})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "Picked", argv
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record == {"services": [{"service": "api", "calls": ["Picked"]}]}, record


def test_a_selection_runs_against_the_story_base_into_the_spec_dir(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane))

    [argv] = scripted.argv["affected"]
    assert argv[argv.index("--out") + 1] == str(_spec_dir() / "qa" / "book"), argv
    assert argv[argv.index("--app") + 1] == str(lane), argv
    assert argv[argv.index("affected") + 1] == "services.api"


def test_the_journeys_of_a_plan_are_a_second_play_and_only_the_first_reloads_the_data(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """`--only` and `--journey` combine as AND in one run, so they cannot share it."""
    scripted = book(plans={"services.api": affected_report(only=["ListX"], by_journey=["Share a list", "Open a list"])})

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    first, second = scripted.argv["run"]
    assert first[first.index("--only") + 1] == "ListX" and "--journey" not in first, first
    assert "--fresh-data" in first, first
    assert "--only" not in second and "--partial" in second, second
    assert [second[i + 1] for i, arg in enumerate(second) if arg == "--journey"] == ["Share a list", "Open a list"]
    assert "--fresh-data" not in second, second


def test_a_plan_of_journeys_alone_plays_one_partial_run_on_fresh_data(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": affected_report(by_journey=["Share a list"])})

    drive_flow(_flow(), env(), _Agent(lane))

    [argv] = scripted.argv["run"]
    assert "--fresh-data" in argv and "--partial" in argv and "--only" not in argv, argv


def _plays_a_whole_book(argv: list[str]) -> bool:
    return "--only" not in argv and "--journey" not in argv


def test_a_whole_plan_plays_what_it_selects_and_never_a_whole_book(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(
        plans={
            "services.api": affected_report(
                "whole", only=["ListX"], by_journey=["Share a list"], reason="the model changed"
            )
        }
    )

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    first, second = scripted.argv["run"]
    assert first[first.index("--only") + 1] == "ListX", first
    assert "--fresh-data" in first, first
    assert "--partial" in second and second[second.index("--journey") + 1] == "Share a list", second
    assert not any(_plays_a_whole_book(argv) for argv in scripted.argv["run"]), scripted.argv["run"]
    assert all("--register-outside" not in argv for argv in scripted.argv["run"])
    assert "- owed to the scheduled whole play: the model changed" in _plan_md()


def test_a_whole_plan_with_nothing_narrowed_plays_nothing_and_is_owed(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": affected_report("whole", reason="a fallback made the plan whole")})
    agent = _Agent(lane)

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert scripted.argv["run"] == []
    assert "- play exit: not played" in _plan_md()
    assert "- owed to the scheduled whole play: a fallback made the plan whole" in _plan_md()


def test_a_story_that_plays_nothing_and_owes_something_goes_back_to_the_seat_with_the_owed_reasons(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book(plans={"services.api": affected_report("whole", reason="a fallback made the plan whole")})
    agent = _Agent(lane)

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    report = agent.args[1]["report"]
    assert "the story's plays" in report, report
    assert "could not be narrowed to any play" in report, report
    assert "- `api`: a fallback made the plan whole" in report, report
    assert "select no play" not in report, report


def test_an_outside_system_book_whose_shared_paths_changed_owes_them_without_holding_the_story(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(outside=("services.api",))

    agent = _Agent(lane, touch="model/records.py")

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])):
        result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert scripted.argv["run"] == []
    assert "- owed to the scheduled whole play: services/api/model/records.py" in _plan_md()


def test_what_a_play_will_cover_is_logged_as_activity_before_the_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[str] = []

    def before() -> None:
        seen.extend(r.getMessage() for r in caplog.records if getattr(r, "activity", False) and "playing" in r.getMessage())

    scripted = book(
        plans={"services.api": affected_report(only=["ListX", "BuildX"], by_journey=["Share a list"])}, on_run=before
    )

    with caplog.at_level(logging.INFO):
        drive_flow(_flow(book_play_minutes=9), env(), _Agent(lane))

    assert scripted.argv["run"]
    assert seen[0] == "playing 2 call(s) and 1 journey(s) of api, limit 9 min", seen


def test_a_changed_function_no_element_names_goes_back_to_the_seat_and_nothing_is_played(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    uncovered = [{"path": "src/api.py", "function": "build"}, {"path": "src/db.py", "function": ""}]
    scripted = book(plans={"services.api": affected_report(uncovered=uncovered)})
    agent = _Agent(lane)

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert scripted.argv["run"] == []
    report = agent.args[1]["report"]
    assert "`src/api.py::build`" in report and "`src/db.py`" in report, report
    assert "`source=`" in report and "ignore pattern" in report, report
    assert "cannot be selected" in report, report


def test_a_selection_that_exits_2_goes_back_to_the_seat_with_its_output(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(affected=(2, 0))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert "ostler book affected services.api" in agent.args[1]["report"], agent.args[1]["report"]
    assert "affected said exit 2" in agent.args[1]["report"], agent.args[1]["report"]
    assert len(scripted.argv["run"]) == 1


def test_a_story_whose_changes_select_no_play_goes_back_to_the_seat(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    diff = {"app_files": 2, "book_files": 0, "not_computed": {"count": 1, "paths": ["docs/a.md"]}}
    scripted = book(plans={"services.api": affected_report("empty", diff=diff, reason="no element names them")})
    agent = _Agent(lane)

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert scripted.argv["run"] == []
    report = agent.args[1]["report"]
    assert "the story's plays" in report and "3 files" in report and "select no play" in report, report
    assert "ignore pattern" in report, report


def test_a_story_that_changed_nothing_passes_with_no_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    diff = {"app_files": 0, "book_files": 0, "not_computed": {"count": 0, "paths": []}}
    scripted = book(plans={"services.api": affected_report("none", diff=diff)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert scripted.argv["run"] == []
    assert "- plan: none" in _plan_md() and "- play exit: not played" in _plan_md()


def test_a_play_that_does_not_end_in_time_goes_to_the_operator_as_an_environment_exit(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(hang=True)
    agent = _Agent(lane)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(book_play_minutes=7), env(), agent)

    assert scripted.timeouts == [7 * 60]
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert "the QA environment" in seen[0], seen
    assert (
        "the play of api did not end within 7 minutes: the story's plays are limited to 7 minutes (book_play_minutes)"
        in seen[0]
    ), seen
    assert "half a report" in seen[0], seen


def test_the_plan_is_written_from_code_with_the_calls_and_the_exit_of_each_play(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    diff = {"app_files": 2, "book_files": 1, "not_computed": {"count": 4, "paths": []}}
    base = git(lane, "rev-parse", "HEAD").stdout.strip()
    book(plans={"services.api": affected_report(only=["ListX", "BuildX"], by_journey=["Share a list"], diff=diff)})

    drive_flow(_flow(), env(), _Agent(lane))

    assert _plan_md() == "\n".join(
        [
            "# QA plan",
            "",
            "whole plays are never run for a story; what the selection could not narrow is listed as owed",
            "",
            "## api",
            "",
            "- plan: partial",
            "- change read: the range since " + base,
            "- calls: ListX, BuildX",
            "- journeys: Share a list",
            "- uncovered: none",
            "- changed files: 7",
            "- files not judged: 4",
            "- play exit: 0",
            "",
        ]
    )


def test_a_whole_plan_plays_its_direct_selection_and_owes_the_rest_capped(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(
        plans={
            "services.api": affected_report(
                "whole", only=["ListX"], by_journey=["Share a list"], owed=[f"reason {i}" for i in range(25)]
            )
        }
    )

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    assert len(scripted.argv["run"]) == 2, scripted.argv["run"]
    owed = "; ".join(f"reason {i}" for i in range(10)) + "; and 15 more"
    assert f"- owed to the scheduled whole play: {owed}" in _plan_md()
    assert "reason 24" not in _plan_md()


def test_the_selection_reads_the_storys_commits_when_they_carry_the_trailer(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    write(lane / "src" / "x.py", "x = 1\n")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "feat: x\n\nStory: STORY-1")
    scripted = book()

    with caplog.at_level(logging.INFO):
        drive_flow(_flow(), env(), _Agent(lane))

    argv = scripted.argv["affected"][0]
    assert argv[argv.index("--story") + 1] == "STORY-1", argv
    assert "reads the 1 commit(s) of story STORY-1" in caplog.text
    assert "- change read: story STORY-1: 1 commit(s), " in _plan_md()


def test_the_selection_falls_back_to_the_range_when_no_commit_carries_the_trailer(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    scripted = book()

    with caplog.at_level(logging.INFO):
        drive_flow(_flow(), env(), _Agent(lane))

    assert all("--story" not in argv for argv in scripted.argv["affected"]), scripted.argv["affected"]
    assert "no commit carries 'Story: STORY-1'" in caplog.text


def _direct(**fields: Any) -> dict[str, Any]:
    return affected_report(
        only=["ListX", "BuildX"],
        by_journey=["Other"],
        direct_journeys=["Share a list"],
        direct_only=["ListX"],
        reached={"calls": 1, "journeys": 1, "causes": []},
    ) | fields


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [0.0]
    monkeypatch.setattr(book_nodes, "_now", lambda: now[0])
    return now


def test_a_direct_plan_plays_its_journeys_first_on_fresh_data_then_its_calls(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": _direct()})

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    first, second = scripted.argv["run"]
    assert "--partial" in first and first[first.index("--journey") + 1] == "Share a list", first
    assert "--fresh-data" in first and "--only" not in first, first
    assert second[second.index("--only") + 1] == "ListX" and "--fresh-data" not in second, second
    assert not any("BuildX" in arg or "Other" in arg for argv in scripted.argv["run"] for arg in argv)


def test_each_direct_play_has_the_whole_limit(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    clock: list[float],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": _direct()}, on_run=lambda: clock.__setitem__(0, clock[0] + 300))

    drive_flow(_flow(book_play_minutes=7), env(), _Agent(lane))

    assert scripted.timeouts == [420, 420]


class _Cuts(otel._NullTelemetry):
    def __init__(self) -> None:
        self.reasons: list[str] = []

    def cut_short(self, reason: str) -> None:
        self.reasons.append(reason)


def test_a_direct_calls_play_cut_at_the_limit_after_green_journeys_is_owed_and_the_check_passes(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book(plans={"services.api": _direct()}, hangs=(2,))
    cuts = _Cuts()
    previous = otel.install(otel.TelemetryHost(active=cuts))
    try:
        result = drive_flow(_flow(), env(), _Agent(lane))
    finally:
        otel.install(previous)

    assert result.status == "passed", result
    assert cuts.reasons == ["the direct calls of api did not finish within 15 min"]
    assert "- owed: the direct calls did not finish within 15 min" in _plan_md()
    assert "- play exit: 0" in _plan_md()


def test_a_direct_journeys_play_cut_at_the_limit_goes_to_the_operator(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book(plans={"services.api": _direct()}, hangs=(1,))
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), _Agent(lane))

    assert "the QA environment" in seen[0], seen


def test_a_direct_calls_play_with_no_journeys_before_it_goes_to_the_operator_at_the_limit(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book(plans={"services.api": _direct(direct_journeys=[])}, hang=True)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), _Agent(lane))

    assert "the QA environment" in seen[0], seen


def test_the_reached_selection_is_listed_as_owed_and_never_played(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    causes = [{"cause": f"acme.go::c{n}", "calls": n, "journeys": 1} for n in (3, 6, 1, 5, 2, 4)]
    scripted = book(plans={"services.api": _direct(reached={"calls": 109, "journeys": 52, "causes": causes})})

    drive_flow(_flow(), env(), _Agent(lane))

    top = ", ".join(f"acme.go::c{n} ({n} calls, 1 journeys)" for n in (6, 5, 4, 3, 2))
    assert (
        f"- reached beyond the direct selection, owed to the scheduled whole play: 109 calls, 52 journeys; top causes: {top}"
        in _plan_md()
    )
    assert "acme.go::c1" not in _plan_md()
    assert not any("BuildX" in arg for argv in scripted.argv["run"] for arg in argv)


def test_a_report_without_direct_fields_plays_only_then_by_journey_as_before(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": affected_report(only=["ListX"], by_journey=["Share a list"])})

    drive_flow(_flow(), env(), _Agent(lane))

    first, second = scripted.argv["run"]
    assert "--only" in first and "--journey" in second, scripted.argv["run"]
    assert "reached beyond" not in _plan_md()


def test_a_direct_plan_that_names_nothing_directly_goes_back_to_the_seat_with_what_it_reaches(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(plans={"services.api": _direct(direct_journeys=[], direct_only=[], reached={"calls": 3, "journeys": 2, "causes": []})})
    agent = _Agent(lane)

    with patch.object(pyflow_park, "wait_for_answer", _parked_at([])), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert scripted.argv["run"] == []
    report = agent.args[1]["report"]
    assert "select no play" in report and "only through shared code" in report, report


def test_the_end_review_runs_once_after_green_plays_and_before_the_stamp(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(changed={"services.api": API_CHANGED})
    seen: list[int] = []
    agent = _Agent(lane, on_review=lambda: seen.append(len(scripted.argv["verified"])))

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert len(agent.review_args) == 1, agent.review_args
    assert seen == [0], seen
    assert len(scripted.argv["verified"]) == 1
    assert "| 1. the thing exists | played |" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")


def test_the_end_review_does_not_run_when_a_play_is_red(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book(run=(1,))
    agent = _Agent(lane)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.review_args == []


def test_the_end_review_does_not_run_when_the_seat_reports_a_finding(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, {"status": "findings", "findings": [FINDING], "calls": CALLS})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert agent.review_args == []


def test_an_unmet_criterion_finishes_refix_with_a_finding_and_no_stamp(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(changed={"services.api": API_CHANGED})
    unmet = {
        "criterion": 1,
        "verdict": "unmet",
        "evidence": "`acme export --all` is no option of the command",
        "target": "acme/cli.py:10",
        "repair": "add the option",
    }
    agent = _Agent(lane, reviews=({"verdicts": [unmet, REVIEWED["verdicts"][1]]},))

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert [f.id for f in result.findings] == ["review-criterion-1"], result.findings
    assert result.findings[0].target == "acme/cli.py:10"
    assert scripted.argv["verified"] == []
    assert _commits(lane, git)[0].startswith("test(acme): play "), _commits(lane, git)[0]
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record == {"services": CALLS}, record


def test_an_unobserved_criterion_passes_and_is_recorded(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    book()
    seen = {"criterion": 2, "verdict": "unobserved", "evidence": "nothing shows it"}
    agent = _Agent(lane, reviews=({"verdicts": [REVIEWED["verdicts"][0], seen]},))

    with caplog.at_level(logging.WARNING):
        result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    record = json.loads((_spec_dir() / "book-qa.json").read_text(encoding="utf-8"))
    assert record["unobserved"] == [seen], record
    assert "unobserved" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")
    assert "observed 1 of 2 criteria nowhere" in caplog.text


def test_a_cut_end_review_asks_the_operator_and_runs_again_on_its_session(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, review_cut=True)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _answers(seen)):
        result = drive_flow(BookQa(story=STORY, operator_mode="auto"), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 1}, agent.counts()
    assert len(agent.review_args) == 2
    (gate,) = seen
    assert "The end review ran out of its 3 h" in gate, gate
    first, second = agent.review_kwargs
    assert first["session_chain"] == second["session_chain"] != ""
    assert first["session_chain"] != agent.kwargs[0]["session_chain"]
    assert second["resume_session"] is True
    assert "Keep the covered services" in str(agent.review_args[1]["operator_context"]), agent.review_args[1]
    assert agent.review_nodes[0].deadline == 10800.0
    assert agent.review_nodes[1].deadline == agent.review_nodes[1].timeout == 10800.0


def test_a_review_that_leaves_a_criterion_out_laps_once_then_asks(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, reviews=({"verdicts": [REVIEWED["verdicts"][0]]},))
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _parked_at(seen)), pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert len(agent.review_args) == 2
    assert "no verdict for criterion 2" in agent.review_args[1]["report"]
    assert "the end review" in seen[0] and "after one more turn" in seen[0], seen


def test_a_review_that_answers_on_its_second_turn_passes(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, reviews=({"verdicts": []}, REVIEWED))

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert len(agent.review_args) == 2


def test_the_review_deadline_is_the_turn_deadline(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane)

    drive_flow(_flow(), env(), agent)
    drive_flow(_flow(turn_minutes=9), env(), agent)

    assert agent.review_nodes[0].deadline == agent.review_nodes[0].timeout == 10800.0
    assert agent.review_nodes[1].deadline == agent.review_nodes[1].timeout == 540.0


def test_the_seats_unreached_claims_and_the_plan_reach_the_review(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    claims = ["no request reaches the report service"]
    agent = _Agent(lane, {"status": "passed", "calls": CALLS, "unreached": claims})

    drive_flow(_flow(), env(), agent)

    [args] = agent.review_args
    assert args["unreached"] == claims
    assert args["criteria"] == ["the thing exists", "the thing is fast"]
    assert args["qa_plan"] == str(_spec_dir() / "qa-plan.md")
    assert args["play_reports"] == str(_spec_dir() / "qa" / "book")


def test_a_story_with_no_criterion_skips_the_review(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    emptied = STORY_MD.replace("- the thing exists", "(none)").replace("- the thing is fast", "(none)")
    write(epics_root() / EPIC / "stories" / STORY / "story.md", emptied)
    book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.review_args == []


def test_the_review_prompt_renders_the_numbered_criteria_and_the_six_verdicts(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(roles.__file__).resolve().parent.parent

    text = render("book_qa/prompts/qa-review.md", {"_node_cwd": str(repo), "services": ["api"], "criteria": ["a", "b"]}, coder)

    assert "1. a" in text and "2. b" in text
    for verdict in ("played", "tested", "recorded", "checked", "unobserved", "unmet"):
        assert f"`{verdict}`" in text, verdict
    assert "Never play a whole book" in text
    assert "A local copy of production data that runs on this machine is local" in text


def test_the_seat_prompt_hands_unreached_claims_to_the_end_review(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(roles.__file__).resolve().parent.parent

    text = render("book_qa/prompts/qa-book.md", {"_node_cwd": str(repo), "services": ["api"]}, coder)

    assert "an end review judges each acceptance criterion" in text
    assert "The scenario QA skips" not in text
