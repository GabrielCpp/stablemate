"""The book lane: coverage, the plays of the book tool, and the stamp."""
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

import pytest
from _epics import epics_root
import _epics
from _books import SHARED_FILES, TODO_BOOK, import_shared, write_todo_book
from _workspace import Workspace, cut_run_worktrees
from ostler.book.index import cache_path
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.failure import TurnDeadlineExceeded

from workhorse_workflows.coder.qa import qa as qa_flow
from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.review import review as review_flow
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.qa.value import StackCopy, StackStatus, StackTarget, StackTornDown
from workhorse_workflows.coder.run_branch.leftover import digest
from workhorse_workflows.coder.work_item import Item, Work
from coder.qa.parked import _Parked, _Resolve, write_proof
STORY = "STORY-1"
EPIC = "EPIC-1"
LEASE = "lease-1"
FOOTER = f"Story: {STORY}"
TEST_FILE = "tests/test_export.py"
TEST_TEXT = "def test_export():\n    assert False\n"
FAILURE = "FAILED test_export - the export is missing"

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
- the thing is fast

## Technical Notes

- the thing is a function

## Implementation Status

- **Status**: Done
"""

JUDGED: dict[str, Any] = {
    "status": "judged",
    "verdicts": [
        {"criterion": 1, "verdict": "played", "evidence": "journey Share a list"},
        {"criterion": 2, "verdict": "tested", "evidence": "tests/test_speed.py::test_fast"},
    ]
}


def _spec_dir() -> Path:
    return _epics.spec_dir(STORY)


MODULE_CALLS = {
    "services.api": ["ListX", "BuildX"],
    "services.api.api": ["ListX", "BuildX"],
    "services.api.http": ["ListX"],
    "services.api.web": ["BuildX"],
    "services.web": ["ShowHome"],
}


JOURNEY = "ShareAList"


def affected_report(plan: str = "partial", **fields: Any) -> dict[str, Any]:
    """The JSON `ostler book affected` writes, with the fields a test names over a quiet default."""
    report: dict[str, Any] = {
        "plan": plan,
        "whole": plan == "whole",
        "reason": "",
        "only": [],
        "by_journey": [JOURNEY],
        "uncovered": [],
        "diff": {"app_files": 1, "book_files": 0, "not_computed": {"count": 0, "paths": []}},
    }
    return report | fields


def index_text(module: str, journeys: tuple[str, ...] = (JOURNEY,)) -> str:
    """The index lines of a book: the calls and the journeys its commands know by name."""
    rows = [("endpoint", call) for call in MODULE_CALLS.get(module, [])] + [("journey", title) for title in journeys]
    return "".join(f"{kind}\t{name}\tx:{name}\td\n" for kind, name in rows)


def played_journeys(argv: list[str]) -> list[str]:
    return [argv[at + 1] for at, word in enumerate(argv) if word == "--journey"]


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
        stops: dict[int, tuple[str, ...]] | None = None,
        on_run: Callable[[], None] | None = None,
        outside: tuple[str, ...] = (),
        reports: dict[int, str] | None = None,
        emit_proof: bool = True,
    ) -> None:
        self.script = {"check": check, "run": run, "verified": verified, "affected": affected, "cells": (0,), "missing": (0,)}
        self.plans, self.reports = plans or {}, reports or {}
        self.stops = stops or {}
        self.on_run = on_run
        self.outside, self.emit_proof = outside, emit_proof
        self.timeouts: list[float | None] = []
        self.argv: dict[str, list[list[str]]] = {"check": [], "run": [], "verified": [], "stale": [], "affected": [], "index": [], "cells": [], "missing": []}
        self.cwds, self.run_cwds = [], []
        self.changed, self.pending = changed or {}, pending or {}
        self.stamped, self.unverified = set(stamped), set(unverified)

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
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text(index_text(argv[argv.index("index") + 1]), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, f"{kept}: unchanged\n", "")
        if verb == "run":
            self.run_cwds.append(cwd)
            self.timeouts.append(timeout)
            if self.on_run:
                self.on_run()
            if (text := self.reports.get(len(self.argv["run"]))) is not None:
                (out := Path(argv[argv.index("--out") + 1])).mkdir(parents=True, exist_ok=True)
                (out / "report.md").write_text(text, encoding="utf-8")
            if titles := self.stops.get(len(self.argv["run"])):
                named = "".join(f"TIMEOUT  {title}\n" for title in titles)
                return subprocess.CompletedProcess(argv, 1, f"## TIMEOUT {titles[0]}\n\nverdict\n0 pass\nred: journeys\n{named}FAIL  Other\n", "")
        codes = self.script[verb]
        code = codes[min(len(self.argv[verb]), len(codes)) - 1]
        if verb == "run" and code == 0 and self.emit_proof and "--out" in argv:
            write_proof(Path(argv[argv.index("--out") + 1]))
        if verb == "affected" and argv[argv.index("affected") + 1] in self.outside:
            return subprocess.CompletedProcess(argv, 0, "the book describes an outside system, nothing to select\n", "")
        if verb == "affected":
            self._affected(argv, code)
        if verb == "verified" and code == 0:
            self.stamped.add(module := argv[argv.index("verified") + 1])
            (Path(cwd) / Path(*module.split(".")) / "STAMPS").write_text("verified\n", encoding="utf-8")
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
            return StackTarget(copies=[StackCopy(near="api", lease=lease, services=self.services)])

        def ensure_stack(logger: Any, stack: StackTarget, repo_dir: str = "") -> StackStatus:
            self.ensured += 1
            return StackStatus(ready=self.ready, failed_step="serve")

        def hold_copy(logger: Any, stack: StackTarget, repo_dir: str = "") -> bool:
            self.held += [held.lease for held in stack.copies]
            return getattr(self, "hold_ok", True)

        def release_copy(logger: Any, stack: StackTarget, repo_dir: str = "") -> StackTornDown:
            self.released += 1
            return StackTornDown(torn_down="yes")

        for fn in (stack_target, ensure_stack, hold_copy, release_copy):
            setattr(fn, NODE_ATTR, replace(node_spec(getattr(qa_flow, fn.__name__)), fn=fn))
            for flow in (qa_flow, review_flow):
                monkeypatch.setattr(flow, fn.__name__, fn)
        return self


class _Agent:
    """The checker's turn, scripted: one reply per turn, and the files it leaves. The builder's book edit is committed before it runs."""

    def __init__(
        self,
        repo: Path,
        *replies: dict[str, Any],
        leaves: dict[str, str] | None = None,
        built: str = "journeys/added.py",
        cut: bool = False,
        on_turn: Callable[[], None] | None = None,
        folder: str = "services/api",
    ) -> None:
        self.repo = repo
        self.replies = replies or (JUDGED,)
        self.leaves = leaves or {}
        self.cut = cut
        self.on_turn = on_turn
        self.nodes: list[Any] = []
        self.kwargs: list[dict[str, Any]] = []
        self.args: list[dict[str, Any]] = []
        self.calls: list[str] = []
        if built:
            self.build(f"{folder}/{built}")

    def build(self, rel: str, text: str = "# built\n", footer: str = "") -> None:
        """Commit one file as the builder does."""
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        for argv in (["add", rel], ["commit", "-qm", f"feat: build {path.name}\n\n{footer}"]):
            subprocess.run(["git", *argv], cwd=self.repo, check=True, capture_output=True)

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        assert stem == "review", f"unexpected agent turn: {stem}"
        self.calls.append(stem)
        self.args.append(ctx.as_dict())
        self.nodes.append(node)
        self.kwargs.append(kwargs)
        if self.on_turn:
            self.on_turn()
        if self.cut:
            self.cut = False
            raise TurnDeadlineExceeded(stem, node.deadline, node.deadline + 1.0)
        for rel, text in self.leaves.items():
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        reply = self.replies[min(len(self.calls), len(self.replies)) - 1]
        return f"(scripted) {node.prompt}", {"notes": f"turn {len(self.calls)}", **reply}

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


def _work(item: str = STORY, kind: str = "story", **payload: Any) -> Work:
    return Work(item=Item(id=item, kind=kind, payload=payload or {"epic": EPIC}))


def _flow(work: Work | None = None, **kwargs: Any) -> Qa:
    return Qa(work=work or _work(), operator_mode="human", **kwargs)


def _review(work: Work | None = None, delivery: bool = True, **kwargs: Any) -> Review:
    return Review(work=work or _work(), operator_mode="human", delivery=delivery, **kwargs)


def _defect(repo: Path, breaks: str = "criterion", number: int = 1, target: str = "acme/cli.py:10") -> dict[str, Any]:
    """A defect whose test fails until `fixed.txt` exists."""
    return {
        "target": target,
        "issue": f"the {breaks} {number} fails",
        "breaks": breaks,
        "number": number,
        "repo": str(repo),
        "test": f"{TEST_FILE}::test_export",
        "command": f"test -e fixed.txt || {{ echo '{FAILURE}'; exit 1; }}",
        "failure": FAILURE,
    }


def _unmet(repo: Path, *defects: dict[str, Any]) -> _Agent:
    """A checker that judges the first criterion unmet and leaves the test of its defects."""
    verdict = {"criterion": 1, "verdict": "unmet", "evidence": "no such option", "target": "acme/cli.py:10"}
    reply = JUDGED | {"verdicts": [verdict, JUDGED["verdicts"][1]], "defects": list(defects) or [_defect(repo)]}
    return _Agent(repo, reply, leaves={TEST_FILE: TEST_TEXT})


def _commits(repo: Path, git: Callable[..., subprocess.CompletedProcess[str]]) -> list[str]:
    return git(repo, "log", "--format=%s%n%b%x00").stdout.split("\0")[:-1]


def test_a_green_pass_plays_one_journey_and_commits_no_book_when_nothing_is_stale(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The happy path is played against the run's copy, and a run with nothing stale leaves the builder's commit last."""
    scripted = book()
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert (result.status, result.cases) == ("passed", [])
    assert agent.calls == [], agent.calls
    [argv] = scripted.argv["run"]
    assert played_journeys(argv) == [JOURNEY] and "--only" not in argv, argv
    assert "--fresh-data" in argv and "--partial" in argv, argv
    assert argv[argv.index("--copy") + 1] == stack_lease(argv), argv
    assert argv[argv.index("services.api") - 1] == "run", argv
    landed = _commits(lane, git)[0]
    assert landed.startswith("feat: build added.py"), landed
    assert git(lane, "status", "--porcelain").stdout == ""
    assert stack.released == 1, stack.released
    assert stack.held == [stack_lease(argv)], stack.held


WEB_CHANGED = "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"

API_CHANGED = "## Changed files no element names\n- src/api.py (1 commits: abc1234)\n"

WEB_BEHIND = WEB_CHANGED + "\n## Changed files no element names\n- web/older.tsx (2 commits: 1111111, 2222222)\n"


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
    scripted = book(changed={"services.web": WEB_CHANGED})
    agent = _Agent(lane)
    base = git(lane, "rev-parse", "HEAD").stdout.strip()

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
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
    agent = _Agent(lane)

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


def test_a_red_play_ends_the_pass_with_its_output_and_neither_checks_nor_stamps(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A red play is the builder's to repair, so no checker is paid for it and no commit is recorded as verified."""
    scripted = book(run=(1,))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert (result.status, result.cases, result.checked) == ("refix", [], False), result
    [problem] = result.problems
    assert "ostler book run services.api" in problem and "run said exit 1" in problem, problem
    assert agent.calls == [] and len(scripted.argv["run"]) == 1, scripted.argv["run"]
    assert scripted.argv["verified"] == []
    assert stack.released == 1, stack.released


def test_a_refused_stamp_ends_the_pass_with_the_refusal(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """`verified` refuses while a changed file is named by no element, and the builder is the one who names it."""
    scripted = book(verified=(1,), changed={"services.api": API_CHANGED})

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert (result.status, result.checked) == ("refix", False), result
    [problem] = result.problems
    assert "ostler book verified" in problem and "verified said exit 1" in problem, problem
    assert len(scripted.argv["verified"]) == 1


def test_a_book_behind_before_the_story_is_not_stamped_and_passes(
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
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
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
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert [_module_of(argv) for argv in scripted.argv["verified"]] == ["services.api"]


def stack_lease(argv: list[str]) -> str:
    return argv[argv.index("--copy") + 1]


def test_a_red_book_check_ends_the_pass_before_any_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A book that does not build cannot be played, so the run must not reach the stack with it."""
    scripted = book(check=(2,))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert "check said exit 2" in result.problems[0], result.problems
    assert scripted.argv["run"] == [] and agent.calls == []


def test_a_play_that_could_not_run_asks_the_operator_and_spends_no_turn(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    """Exit 3 says nothing about the story, so it is never a refix."""
    scripted = book(run=(3,))
    agent = _Agent(lane)
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.counts() == {}, agent.counts()
    assert len(scripted.argv["run"]) == 1
    (asked,) = resolve.asked
    assert "ostler book run" in asked.note and "run said exit 3" in asked.note, asked


def test_a_stack_that_did_not_come_up_asks_the_operator_before_any_turn(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    """No agent can repair a stack, so no turn is paid for one."""
    stack.ready = "no"
    book()
    agent = _Agent(lane)
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.calls == [], agent.calls
    (asked,) = resolve.asked
    assert "The stack did not come up" in asked.note and "`serve`" in asked.note, asked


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
    book(changed={"services.api.api": API_CHANGED})

    drive_flow(_flow(), env(), _Agent(workspace_lane.artifacts, folder=WORKSPACE_BOOK))

    landed = git(workspace_lane.artifacts, "show", "--name-only", "--format=%s", "HEAD").stdout
    assert landed.startswith("test("), landed
    assert "services/api/api/STAMPS" in landed, landed
    assert git(workspace_lane.api, "rev-parse", "HEAD").stdout == api_head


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
    book(changed={"services.api.api": API_CHANGED})

    drive_flow(_flow(), env(), _Agent(run_trees.artifacts, folder=WORKSPACE_BOOK))

    assert git(workspace_lane.artifacts, "rev-parse", "HEAD").stdout == main_head
    landed = git(run_trees.artifacts, "show", "--name-only", "--format=%s", "HEAD").stdout
    assert landed.startswith("test("), landed
    assert "services/api/api/STAMPS" in landed, landed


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


def test_a_book_commit_takes_the_shared_folder_and_the_stack_of_a_three_layer_book(
    lane: Path, write: Callable[[Path, str], Path], git: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    changed = ["services/api/service.py", "services/shared/actors.py", "services/stack/stack.yml"]
    for rel in changed:
        write(lane / rel, 'service = Service("api", about="Keeps notes.")\n')

    result = book_nodes.commit_service_book(logging.getLogger("test"), ["api"], repo_dir=str(lane))

    assert result.refused == "", result.refused
    assert sorted(git(lane, "show", "--name-only", "--format=", "HEAD").stdout.split()) == changed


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


def test_a_refused_book_commit_is_logged_with_each_path_and_ends_the_pass(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A product file left changed by the time of the commit must reach the builder by name."""
    book()
    drive_flow(_flow(), env(), _Agent(lane))
    book(on_run=lambda: write(lane / "README.md", "stray\n"))

    with caplog.at_level(logging.WARNING):
        result = drive_flow(_flow(), env(), _Agent(lane, built=""))

    logged = [record.getMessage() for record in caplog.records if "the book commit was refused" in record.getMessage()]
    assert logged and all("`README.md`" in line for line in logged), caplog.text
    assert result.status == "refix", result
    assert "the book commit" in result.problems[0] and "`README.md`" in result.problems[0], result.problems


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


def test_a_book_whose_pointers_exist_passes_the_check(repo: Path) -> None:
    write_todo_book(repo)
    shutil.copy(TODO_BOOK / "app.py", repo / "app.py")

    played = book_nodes.book_check(logging.getLogger("test"), "api", repo_dir=str(repo))

    assert played.exit_code == 0, played.output


def test_a_play_has_no_limit_of_its_own(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book()

    drive_flow(_flow(), env(), _Agent(lane))

    assert scripted.timeouts == [None]


def test_the_modules_of_a_namespaced_book_are_found_under_its_repository_folder(tmp_path: Path) -> None:
    for surface in ("http", "web"):
        (tmp_path / "services" / "acme" / "groom" / surface).mkdir(parents=True)
        (tmp_path / "services" / "acme" / "groom" / surface / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")
    (tmp_path / "services" / "acme" / "api").mkdir(parents=True)
    (tmp_path / "services" / "acme" / "api" / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")

    assert book_nodes.book_modules(tmp_path, "services.acme", "groom") == ("services.acme.groom.http", "services.acme.groom.web")
    assert book_nodes.book_modules(tmp_path, "services.acme", "api") == ("services.acme.api",)
    assert book_nodes.book_dir("services.acme", "api") == "services/acme/api"


def _two_surfaces(
    repo: Path, git: Callable[..., subprocess.CompletedProcess[str]], write: Callable[[Path, str], Path]
) -> None:
    (repo / "services" / "api" / "service.py").unlink()
    for surface, journeys in (("http", ()), ("web", (JOURNEY,))):
        write(repo / "services" / "api" / surface / "service.py", f"# the api {surface} surface\n")
        write(Path(cache_path(str(repo / "services" / "api" / surface))), index_text(f"services.api.{surface}", journeys))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: split the api book by surface")


def test_a_book_with_two_surfaces_checks_each_and_plays_the_one_that_holds_the_journey(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The surface without the journey would play nothing and pass, so only the one whose index lists it is asked."""
    _two_surfaces(lane, git, write)
    scripted = book()

    result = drive_flow(_flow(), env(), _Agent(lane, built="web/journeys/added.py"))

    assert result.status == "passed", result
    checked = [argv[argv.index("check") + 1] for argv in scripted.argv["check"]]
    assert checked[:2] == ["services.api.http", "services.api.web"], checked
    assert [(_module_of(argv), played_journeys(argv)) for argv in scripted.argv["run"]] == [("services.api.web", [JOURNEY])]


def _plan_md() -> str:
    return (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")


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


def test_a_changed_function_no_element_names_goes_back_to_the_builder(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    uncovered = [{"path": "src/api.py", "function": "build"}, {"path": "src/db.py", "function": ""}]
    book(plans={"services.api": affected_report(uncovered=uncovered)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix" and agent.calls == [], result

    [report] = result.problems
    assert "`src/api.py::build`" in report and "`src/db.py`" in report, report
    assert "`SOURCES`" in report and "patterns for code left out" in report, report
    assert "cannot be selected" in report, report


def test_a_selection_that_exits_2_ends_the_pass_with_its_output(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(affected=(2,))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    [report] = result.problems
    assert "ostler book affected services.api" in report and "affected said exit 2" in report, report
    assert scripted.argv["run"] == [] and agent.calls == []


def test_a_story_that_changed_nothing_passes_with_no_play(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    diff = {"app_files": 0, "book_files": 0, "not_computed": {"count": 0, "paths": []}}
    scripted = book(plans={"services.api": affected_report("none", diff=diff, by_journey=[])})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
    assert scripted.argv["run"] == []
    assert "- happy path: none played" in _plan_md()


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
