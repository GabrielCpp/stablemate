"""The stand-ins and helpers the story line's tests drive it with."""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow import Done, Workflow
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.kit import commit_all, commit_paths
from workhorse_workflows.coder.shared import commits
from workhorse_workflows.coder.story_line import story_line as coder_main
from workhorse_workflows.coder.shared.schemas.ci import CiChecks, CiStatus
from workhorse_workflows.coder.shared.schemas.docs import DocsResult, DocsStatus
from workhorse_workflows.coder.shared.schemas.qa import (
    QaFinding,
    QaFlowResult,
    QaFlowStatus,
    QaResult,
)
from workhorse_workflows.coder.shared.schemas.review import ReviewOutcome
from workhorse_workflows.coder.work_item import Outcome, Work, story_of

EPIC = "EPIC-1"
RUN_BRANCH = "run/t"
MILESTONE = "0001-launch"


STORY_MD = """---
id: {slug}
type: story
{services}---

# {title}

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

- **Status**: {status}
"""

GAVE_UP = "QA FAILED after 3 QA-plan review revision attempts — needs manual review"

BLOCK_REASON = "the handler allows every origin when the allow-list is unset"


def _story_message(package: str, slug: str) -> str:
    """The subject a real dev agent is told to write, built from the shared helper."""
    return commits.message(
        "feat", commits.scope(package), f"story {slug}", story=slug
    )


class _StubFlow(Workflow):
    """Every keyword the graph's handoffs pass, because `Workflow` forbids extras."""

    story: str = ""
    epic: str = ""
    preexisting: tuple[str, ...] = ()
    operator_mode: str = ""
    target_env: str = ""
    lease: str = ""
    book_play_minutes: int = 15
    turn_minutes: int = 180
    sandbox: bool = False
    repo: str = ""
    branch: str = ""
    base: str = ""
    base_branch: str = ""
    work_id: str = ""
    follow_up_title: str = ""
    follow_up_reason: str = ""
    note: str = ""
    worklist_dir: str = ""
    spec_book_paths: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()
    ask: Any = None
    work: Any = None


class _Sub:
    """The five stand-ins, their call log, and the one file the dev owner writes."""

    def __init__(
        self,
        repo: Path,
        *,
        changes: bool = True,
        leave_dirty: bool = False,
        leftover: str = "",
        dev_status: Literal["passed", "replan"] = "passed",
        docs_status: DocsStatus = "passed",
        docs_notes: str = "",
        spec_page: str = "",
        qa_status: QaFlowStatus = "passed",
        qa_statuses: list[QaFlowStatus] | None = None,
        book_statuses: list[QaFlowStatus] | None = None,
        ci_status: CiStatus = "passed",
        explode: set[str] | None = None,
        resolve_text: str = "",
    ) -> None:
        self.repo = repo
        self.resolve_text = resolve_text
        self.changes = changes
        self.leave_dirty = leave_dirty
        self.leftover = leftover
        self.dev_status: Literal["passed", "replan"] = dev_status
        self.docs_status: DocsStatus = docs_status
        self.docs_notes = docs_notes
        self.spec_page = spec_page
        self.dirty_at_qa: list[str] = []
        self.dirty_at_dev: list[str] = []
        self.qa_status: QaFlowStatus = qa_status
        self.qa_statuses: list[QaFlowStatus] = qa_statuses or []
        self.book_statuses: list[QaFlowStatus] = book_statuses or []
        self.book_calls: list[str] = []
        self.book_seen: list[_StubFlow] = []
        self.ci_status: CiStatus = ci_status
        self.explode = explode or set()
        self.calls: list[str] = []
        self.seen: list[_StubFlow] = []
        self.reports: list[ReviewOutcome] = []
        self.run_dir = Path()
        self.reviewed: list[Work] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> _Sub:
        for name, reply in (
            ("Dev", self._dev),
            ("Review", self._review),
            ("Docs", self._docs),
            ("Qa", self._qa),
            ("FixCi", self._fix_ci),
            ("Resolve", lambda _child: self.resolve_text),
        ):
            monkeypatch.setattr(coder_main, name, self._flow(name, reply))
        monkeypatch.setattr(
            coder_main, "BookQa", self._flow("BookQa", self._book, calls=self.book_calls, seen=self.book_seen)
        )
        return self

    def _flow(
        self,
        name: str,
        reply: Callable[[_StubFlow], Any],
        calls: list[str] | None = None,
        seen: list[_StubFlow] | None = None,
    ) -> type:
        """A real `Workflow` subclass named for the flow it stands in for."""
        seen = (self.seen if calls is None else []) if seen is None else seen
        calls = self.calls if calls is None else calls
        explode = self.explode

        def start(child: _StubFlow) -> Done:
            calls.append(name)
            seen.append(child)
            if name in explode:
                raise RuntimeError(f"killed during {name}")
            return Done(reply(child))

        return type(name, (_StubFlow,), {"start": start})

    def calls_to(self, name: str) -> list[_StubFlow]:
        return [c for n, c in zip(self.calls, self.seen, strict=True) if n == name]


    def _tree(self, child: _StubFlow) -> Path:
        """Where the lane works: the story worktree it was handed, else the checkout."""
        return Path(child.repo_dir) if child.repo_dir else self.repo

    def _review(self, child: _StubFlow) -> ReviewOutcome:
        self.reviewed.append(child.work)
        return self.reports.pop(0) if self.reports else ReviewOutcome(status="clean")

    def _dev(self, child: _StubFlow) -> Outcome:
        story = story_of(child.work.item)
        tree = self._tree(child)
        self.dirty_at_dev = _dirty(tree).splitlines()
        if self.changes:
            path = tree / "src" / f"{story}.py"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {story}\n", encoding="utf-8")
            commit_paths(
                tree,
                _story_message(self.repo.name, story),
                f"src/{story}.py",
            )
        return Outcome(status=self.dev_status, notes="rescope to the epic")

    def _leave_behind(self, tree: Path, story: str) -> None:
        if self.leave_dirty and self.calls.count("Qa") == 1:
            extra = tree / "src" / f"{story}-extra.py"
            extra.write_text("# left behind\n", encoding="utf-8")
        if self.leftover and self.calls.count("Qa") == 1:
            extra = tree / self.leftover.format(story=story)
            extra.parent.mkdir(parents=True, exist_ok=True)
            extra.write_text("# left behind\n", encoding="utf-8")

    def _docs(self, child: _StubFlow) -> DocsResult:
        tree = self._tree(child)
        if self.spec_page:
            page = tree / self.spec_page
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("JOURNEY = 1\n", encoding="utf-8")
        return DocsResult(status=self.docs_status, notes=self.docs_notes)

    def _qa(self, child: _StubFlow) -> QaFlowResult:
        tree = self._tree(child)
        self.dirty_at_qa = _dirty(tree).splitlines()
        status = self.qa_statuses.pop(0) if self.qa_statuses else self.qa_status
        self._leave_behind(tree, child.story)
        return QaFlowResult(
            status=status,
            qa=QaResult(status="passed" if status == "passed" else "failed"),
            operator_notes="",
        )

    def _book(self, child: _StubFlow) -> QaFlowResult:
        status = self.book_statuses.pop(0) if self.book_statuses else "passed"
        findings = (
            [QaFinding(id="book-1", target="acme/services/api", issue="the claim fails")]
            if status == "refix"
            else []
        )
        return QaFlowResult(
            status=status,
            qa=QaResult(status="failed" if findings else "passed"),
            findings=findings,
        )

    def _fix_ci(self, child: _StubFlow) -> CiChecks:
        return CiChecks(status=self.ci_status, summary="")





class _Agent:
    """The graph's own prompts."""

    def __init__(self, *, services: list[dict[str, Any]] | None = None) -> None:
        self.services = services if services is not None else []
        self.calls: list[str] = []
        self.replans: list[str] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        data = ctx.as_dict()
        self.calls.append(stem)
        handler = getattr(self, f"_{stem.replace('-', '_')}", None)
        assert handler is not None, f"unexpected agent turn: {stem}"
        return f"(scripted) {node.prompt}", handler(data)

    def _plan_story(self, data: dict[str, Any]) -> dict[str, Any]:
        """Write the plan the drain's `resolve_impl_context` then decodes for real."""
        spec = Path(data["spec_dir"])
        spec.mkdir(parents=True, exist_ok=True)
        (spec / "plan-context.json").write_text(
            json.dumps({"services": self.services, "implementation_order": []}, indent=2) + "\n",
            encoding="utf-8",
        )
        root = Path.cwd()
        commit_all(root, commits.message("docs", commits.scope(root.name), "plan a drained item"))
        return {"status": "done", "summary": "one AC, one fix"}

    def _qa_fix_item(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"status": "passed", "notes": ""}

    def _replan_epic(self, data: dict[str, Any]) -> dict[str, Any]:
        self.replans.append(data["operator_context"])
        return {"status": "done", "notes": "re-grounded the epic"}





def _output(run_env: RunEnv, node: Any) -> Any:
    return json.loads((run_env.writer.run_dir / node.__name__ / "output.json").read_text())


def _head(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _on(repo: Path, branch: str) -> Path:
    """The worktree *branch* is checked out in."""
    return core_config.checkout_on(repo, branch)


def _checkout_state(repo: Path) -> tuple[str, str, str]:
    """HEAD, branch and porcelain status of one checkout."""
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        ).stdout

    return git("rev-parse", "HEAD"), git("branch", "--show-current"), git("status", "--porcelain", "-uall")


def _dirty(repo: Path) -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _subjects(repo: Path) -> list[str]:
    return subprocess.run(
        ["git", "log", "--all", "--format=%s"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.splitlines()


def _booked_epic(epic: Callable[..., Path], write: Callable[[Path, str], Path], git: Callable[..., subprocess.CompletedProcess], count: int = 1) -> Path:
    """An epic whose stories name `app`, whose executable book is committed."""
    repo = epic(count=count, services="services: [app]\n")
    write(repo / "services" / "app" / "service.py", "SERVICE = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "the app book")
    return repo
