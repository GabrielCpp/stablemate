"""End-to-end tests for `coder`'s main graph — the epic/story loop itself."""
from __future__ import annotations

import ast
import json
import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest
from pydantic import ValidationError
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.artifacts import ArtifactWriter
from workhorse.pyflow import Done, Workflow, WorkflowFailed
from workhorse.pyflow.driver import read_resume
from workhorse.pyflow.engine import RunEnv
from workhorse.pyflow.run import _instantiate
from workhorse.records import parse_checkpoint

from workhorse_workflows.kit import commit_all, commit_paths
from workhorse_workflows.kit.qa import runner as qa_runner
from workhorse_workflows.coder.main import flow as coder_main
from workhorse_workflows.coder.shared import commits, delivery
from workhorse_workflows.coder.shared.schemas.backlog import FixPick
from workhorse_workflows.coder.book_qa import nodes as book_nodes
from workhorse_workflows.coder.shared.schemas.book_qa import ServiceCalls
from workhorse_workflows.coder.main.nodes import pr
from workhorse_workflows.coder.main.nodes.spec import record_spec_book_paths
from workhorse_workflows.coder.shared.branches import open_story
from workhorse_workflows.coder.shared import work
from workhorse_workflows.coder.shared.queue import ALL_EPICS, begin_run, resolve_launch
from workhorse_workflows.coder.shared.story_commit import (
    check_repos_clean,
    commit_leftovers,
    stamp_story_passed,
)
from workhorse_workflows.coder.shared.story import prepare_story
from workhorse_workflows.coder.shared.schemas.ci import CiChecks, CiStatus
from workhorse_workflows.coder.shared.schemas.docs import DocsResult, DocsStatus
from workhorse_workflows.coder.shared.schemas.qa import (
    QaFinding,
    QaFlowResult,
    QaFlowStatus,
    QaResult,
)
from workhorse_workflows.coder.shared.schemas.dev_story import DevOutcome
from workhorse_workflows.coder.main import Coder
from _epics import epics_root, spec_dir
from _milestones import milestone_folder

EPIC = "EPIC-1"
RUN_BRANCH = "coder/t"
MILESTONE = "0001-launch"


def _milestone(repo: Path, *epics: str, status: str = "approved", name: str = "0001-launch") -> Path:
    """A milestone that lists *epics*, the list a launch over every epic reads."""
    path = milestone_folder(repo, name) / "milestone.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    listed = "".join(f"- {e}\n" for e in epics)
    path.write_text(
        f"---\ntype: milestone\ntitle: Launch\nstatus: {status}\nepics:\n{listed}---\n# Launch\n",
        encoding="utf-8",
    )
    return path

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

BULLET = "widget-pagination"
BULLET_TEXT = "the widget list does not paginate"
FIX_SLUG = "the-widget-list-does-not-paginate"
BACKLOG = f"""# Backlog

## Filed by coder

- [{BULLET}] {BULLET_TEXT}
"""

BLOCK_REASON = "the handler allows every origin when the allow-list is unset"


@pytest.fixture(autouse=True)
def _ambient_github_token_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A token in the developer's shell, which `resolve_github_token` must never pick up."""
    monkeypatch.setenv("GH_TOKEN", "ambient-token")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")


@pytest.fixture
def epic(
    repo: Path,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> Callable[..., Path]:
    """An epic of N stories that a milestone lists, committed — so the tree starts clean."""

    def _epic(count: int = 1, status: str = "Not started", services: str = "") -> Path:
        slugs = [f"STORY-{n}" for n in range(1, count + 1)]
        stories = "\n".join(f"### {slug}\n\n- title: Story {slug}\n" for slug in slugs)
        write(
            epics_root() / EPIC / "epic.md",
            f"---\nid: {EPIC}\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n{stories}",
        )
        for slug in slugs:
            write(
                epics_root() / EPIC / "stories" / slug / "story.md",
                STORY_MD.format(slug=slug, title=f"Story {slug}", status=status, services=services),
            )
        _milestone(repo, EPIC)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Plan one epic", "--allow-empty")
        return repo

    return _epic


@pytest.fixture
def workspace(
    tmp_path: Path,
    repo: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    name_workspace: Callable[[dict[str, Path]], None],
) -> Path:
    """A named workspace listing one code repo, for the drain's `resolve_impl_context`."""
    root = tmp_path / "ws"
    api = root / "api"
    api.mkdir(parents=True)
    git(api, "init", "-q", "-b", "main")
    write(api / "README.md", "# api\n")
    git(api, "add", "-A")
    git(api, "commit", "-qm", "Initial commit")
    name_workspace({"api": api})
    return root


def _story_message(package: str, slug: str) -> str:
    """The subject a real dev agent is told to write, built from the shared helper."""
    return commits.message(
        "feat", commits.scope(package), f"story {slug}", story=slug
    )


class _StubFlow(Workflow):
    """Every keyword the graph's five handoffs pass, because `Workflow` forbids extras."""

    story: str = ""
    epic: str = ""
    preexisting: tuple[str, ...] = ()
    operator_mode: str = ""
    target_env: str = ""
    lease: str = ""
    book_play_minutes: int = 15
    book_base_play: bool = True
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
    rerun: bool = False
    scope: tuple[str, ...] = ()


class _Sub:
    """The five stand-ins, their call log, and the one file the dev owner writes."""

    def __init__(
        self,
        repo: Path,
        *,
        changes: bool = True,
        leave_dirty: bool = False,
        leftover: str = "",
        late: str = "",
        dev_status: Literal["ready", "replan"] = "ready",
        docs_status: DocsStatus = "passed",
        docs_notes: str = "",
        spec_page: str = "",
        qa_status: QaFlowStatus = "passed",
        qa_statuses: list[QaFlowStatus] | None = None,
        book_statuses: list[QaFlowStatus] | None = None,
        booked: bool = False,
        ci_status: CiStatus = "passed",
        explode: set[str] | None = None,
    ) -> None:
        self.repo = repo
        self.changes = changes
        self.leave_dirty = leave_dirty
        self.leftover = leftover
        self.late = late
        self.dev_status: Literal["ready", "replan"] = dev_status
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
        self.booked = booked
        self.ci_status: CiStatus = ci_status
        self.explode = explode or set()
        self.calls: list[str] = []
        self.seen: list[_StubFlow] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> _Sub:
        for name, reply in (
            ("Dev", self._dev),
            ("Docs", self._docs),
            ("Qa", self._qa),
            ("FixCi", self._fix_ci),
            ("Fix", self._fix),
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

    def _dev(self, child: _StubFlow) -> DevOutcome:
        tree = self._tree(child)
        self.dirty_at_dev = _dirty(tree).splitlines()
        if self.changes:
            path = tree / "src" / f"{child.story}.py"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {child.story}\n", encoding="utf-8")
            if not (self.leave_dirty and self.calls.count("Dev") == 1):
                commit_paths(
                    tree,
                    _story_message(self.repo.name, child.story),
                    f"src/{child.story}.py",
                )
        if self.leftover and self.calls.count("Dev") == 1:
            extra = tree / self.leftover.format(story=child.story)
            extra.parent.mkdir(parents=True, exist_ok=True)
            extra.write_text("# left behind\n", encoding="utf-8")
        if child.worklist_dir:
            held = work.worklist(child.worklist_dir)
            ids = [it.id for it in work.open_findings(held, child.work_id)]
            work.move(held, ids, work.SETTLED, kind=work.FINDING, by="settlement")
        return DevOutcome(status=self.dev_status, operator_notes="rescope to the epic")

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
        return QaFlowResult(
            status=status,
            qa=QaResult(status="passed" if status == "passed" else "failed"),
            operator_notes="",
        )

    def _book(self, child: _StubFlow) -> QaFlowResult:
        if self.booked:
            book_nodes.write_book_record(
                logging.getLogger("test"), str(spec_dir(child.story)), [ServiceCalls(service="app")]
            )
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

    def _fix(self, child: _StubFlow) -> FixPick:
        """The drain, run to dry — which is the only shape `Fix` ever returns to a parent."""
        if self.late and self.calls.count("Fix") == 1:
            extra = self._tree(child) / self.late
            extra.parent.mkdir(parents=True, exist_ok=True)
            extra.write_text("# written after qa passed\n", encoding="utf-8")
        return FixPick(has_fix=False, reason="the backlog is dry")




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
    assert sub.calls == ["Docs", "Dev", "Qa", "Fix"], sub.calls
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
    monkeypatch: pytest.MonkeyPatch,
    booked: bool,
) -> None:
    repo = epic()
    sub = _Sub(repo, booked=booked).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    lease = qa_runner.copy_lease(run_env.writer.run_id)
    judged = sub.book_seen if booked else sub.calls_to("Qa")
    lanes = [*sub.calls_to("Dev"), *judged]
    assert len(lanes) == 2, lanes
    assert {lane.lease for lane in lanes} == {lease}, [lane.lease for lane in lanes]


def test_a_story_a_book_judged_never_enters_scenario_qa(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo, booked=True).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls == ["Docs", "Dev", "Fix"], sub.calls
    assert sub.book_calls == ["BookQa"], sub.book_calls
    assert _output(run_env, stamp_story_passed)["stamped"] is True


def test_a_leftover_of_a_booked_story_reproves_through_the_books(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo, late="src/late.py", booked=True).install(monkeypatch)

    result = drive_flow(Coder(), env(), _Agent())

    assert result.status == "skipped", result
    assert sub.book_calls == ["BookQa", "BookQa"], sub.book_calls
    assert "Qa" not in sub.calls, sub.calls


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
    _milestone(repo, "EPIC-2", EPIC)

    launch = resolve_launch(logging.getLogger("test"), repo_dir=str(repo))

    assert [(e.epic, e.slug) for e in launch.entries] == [("EPIC-2", "OTHER-1"), (EPIC, "STORY-1")]


def test_a_launch_over_every_epic_skips_a_superseded_milestone(
    epic: Callable[..., Path], write: Callable[[Path, str], Path]
) -> None:
    repo = epic()
    _second_epic(write, "EPIC-2", "OTHER-1")
    _milestone(repo, "EPIC-2", status="superseded", name="0002-dropped")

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
    _milestone(repo, *listed)

    with pytest.raises(WorkflowFailed, match=refusal):
        resolve_launch(logging.getLogger("test"), repo_dir=str(repo))


def _booked_epic(epic: Callable[..., Path], write: Callable[[Path, str], Path], git: Callable[..., subprocess.CompletedProcess], count: int = 1) -> Path:
    """An epic whose stories name `app`, whose executable book is committed."""
    repo = epic(count=count, services="services: [app]\n")
    write(repo / "services" / "app" / "service.py", "SERVICE = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "the app book")
    return repo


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

    drive_flow(Coder(story="STORY-1"), run_env, _Agent())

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
    assert sub.calls == ["Docs", "Dev", "Qa", "Fix"], sub.calls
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

    drive_flow(Coder(story="STORY-1"), run_env, _Agent())

    [dev] = sub.calls_to("Dev")
    assert dev.work_id == "STORY-1"
    assert dev.branch == _output(run_env, open_story)["story_branch"] == "story/STORY-1"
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


def test_an_all_run_works_every_story_on_the_one_run_branch_and_opens_no_pr_offline(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every story of an all run is built on `coder/NAME`, and the checkout stays where it was."""
    repo = epic(count=2)
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert [c.branch for c in sub.calls_to("Dev")] == [RUN_BRANCH, RUN_BRANCH], sub.calls
    assert _output(run_env, open_story) == {
        "base_branch": "main",
        "story_branch": RUN_BRANCH,
        "worktree": _output(run_env, open_story)["worktree"],
        "held": "",
    }
    assert _head(repo) == "main"
    assert result.status == "skipped", result
    assert "FixCi" not in sub.calls, sub.calls


def _run_branches(repo: Path) -> list[str]:
    return subprocess.run(
        ["git", "branch", "--format=%(refname:short)", "--list", "story/*", "epic/*", "coder/*"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.split()


@pytest.mark.parametrize(
    ("launched", "story", "branch"),
    [(EPIC, "", f"epic/{EPIC}"), (ALL_EPICS, "STORY-1", "story/STORY-1"), (ALL_EPICS, "", RUN_BRANCH)],
)
def test_a_run_cuts_one_branch_named_for_its_mode(
    launched: str,
    story: str,
    branch: str,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A story run cuts `story/ID`, an epic run `epic/ID`, an all run `coder/NAME`, and nothing else, leaving the checkout alone."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(epic=launched, story=story), env(), _Agent())

    assert _head(repo) == "main"
    assert _run_branches(repo) == [branch]
    assert sub.calls == ["Docs", "Dev", "Qa", "Fix"], sub.calls


def test_the_cut_leaves_its_record_in_the_repository(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    _Sub(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(story="STORY-1"), run_env, _Agent())

    assert delivery.read_record(repo, "story/STORY-1") == delivery.Record(
        parent="",
        fork=subprocess.run(
            ["git", "rev-parse", "main"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip(),
        run=str(run_env.writer.run_dir),
    )


def test_coder_has_no_commit_delivery() -> None:
    with pytest.raises(ValidationError):
        Coder.model_validate({"delivery": "commit"})
    with pytest.raises(ValidationError):
        Coder.model_validate({"branch": "ACME-3"})


def test_a_finished_epic_leaves_the_milestones_as_they_were(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run tracks what it finished on its own worklist, so no shared list changes and the tree stays clean."""
    repo = epic()
    _Sub(repo).install(monkeypatch)
    before = (milestone_folder(repo, MILESTONE) / "milestone.md").read_text(encoding="utf-8")

    drive_flow(Coder(), env(), _Agent())

    assert (milestone_folder(repo, MILESTONE) / "milestone.md").read_text(encoding="utf-8") == before
    assert not [s for s in _subjects(repo) if "prune" in s], _subjects(repo)
    assert _dirty(repo) == "", _dirty(repo)


def test_an_opened_pr_goes_to_the_ship_lane_for_ci_and_stays_open(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ship lane gets CI green on the epic branch, and with no base it merges nothing."""
    repo = epic()
    subprocess.run(["git", "remote", "add", "origin", "https://example.com/acme.git"], cwd=repo, check=True)
    sub = _Sub(repo).install(monkeypatch)
    opened: list[tuple[str, str, str, str]] = []

    def _push_and_pr(
        logger: Any, path: Path, branch: str, base: str, title: str, body: str, token: str
    ) -> tuple[str, str]:
        opened.append((branch, base, title, body))
        return "opened", f"https://example.com/{path.name}/pull/1"

    monkeypatch.setattr(pr, "resolve_github_token", lambda path: "token")
    monkeypatch.setattr(pr, "_push_and_pr", _push_and_pr)

    result = drive_flow(Coder(epic=EPIC, operator_mode="human"), env(), _Agent())

    [(branch, base, title, body)] = opened
    assert (branch, base, title) == ("epic/EPIC-1", "main", "feat(acme): epic One")
    assert "- `STORY-1`" in body, body
    (lane,) = sub.calls_to("FixCi")
    assert (lane.branch, lane.base, lane.operator_mode) == ("epic/EPIC-1", "", "human")
    assert result.status == "passed", result


def test_a_run_over_two_epics_opens_and_ships_one_pr(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An all run delivers one branch: one PR for every story of every epic, and one ship lane."""
    repo = epic()
    write(
        epics_root() / "EPIC-2" / "epic.md",
        "---\nid: EPIC-2\ntitle: Epic Two\nstatus: active\n---\n\n# Epic Two\n\n## Stories\n\n### STORY-2\n\n- title: Story STORY-2\n",
    )
    write(
        epics_root() / "EPIC-2" / "stories" / "STORY-2" / "story.md",
        STORY_MD.format(slug="STORY-2", title="Story STORY-2", status="Not started", services=""),
    )
    _milestone(repo, EPIC, "EPIC-2")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Plan a second epic", "--allow-empty")
    git(repo, "remote", "add", "origin", "https://example.com/acme.git")
    sub = _Sub(repo).install(monkeypatch)
    opened: list[tuple[str, str, str, str]] = []

    def _push_and_pr(
        logger: Any, path: Path, branch: str, base: str, title: str, body: str, token: str
    ) -> tuple[str, str]:
        opened.append((branch, base, title, body))
        return "opened", f"https://example.com/{path.name}/pull/{len(opened)}"

    monkeypatch.setattr(pr, "resolve_github_token", lambda path: "token")
    monkeypatch.setattr(pr, "_push_and_pr", _push_and_pr)

    drive_flow(Coder(operator_mode="human"), env(), _Agent())

    assert [item[0] for item in opened] == [RUN_BRANCH], opened
    assert opened[0][2] == "feat(acme): coder run t", opened[0][2]
    assert "- `STORY-1`" in opened[0][3] and "- `STORY-2`" in opened[0][3], opened[0][3]
    assert [lane.branch for lane in sub.calls_to("FixCi")] == [RUN_BRANCH]


def test_the_epic_reaches_the_sub_flows_and_story_mode_passes_its_own(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_story_epic` — the *story's* epic, which in story mode is discovered by scanning."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(story="STORY-1"), env(), _Agent())

    assert [c.epic for c in sub.calls_to("Dev")] == [EPIC]
    assert [c.epic for c in sub.calls_to("Qa")] == [EPIC]


def test_turn_minutes_reaches_every_lane(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(turn_minutes=7), env(), _Agent())

    assert {"Docs", "Dev", "Qa", "Fix"} <= set(sub.calls), sub.calls
    assert {c.turn_minutes for c in sub.seen} == {7}, sub.seen


def test_every_handoff_passes_turn_minutes() -> None:
    tree = ast.parse(Path(coder_main.__file__).read_text(encoding="utf-8"))
    handoffs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "handoff"
    ]

    assert len(handoffs) == 7, len(handoffs)
    for call in handoffs:
        assert "turn_minutes" in {k.arg for k in call.keywords}, ast.unparse(call)


@pytest.mark.parametrize("value", [0, -1, 1.5, "abc"])
def test_turn_minutes_must_be_a_positive_whole_number(value: Any) -> None:
    with pytest.raises(WorkflowFailed, match="turn_minutes"):
        _instantiate(Coder, {"turn_minutes": value})


def test_a_launch_that_still_sets_review_minutes_is_refused() -> None:
    with pytest.raises(WorkflowFailed, match="review_minutes"):
        _instantiate(Coder, {"review_minutes": 20})


def test_the_operators_uncommitted_files_never_reach_a_story_worktree(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A story starts in a worktree cut from a commit, so no lane has anything already dirty to subtract."""
    repo = epic()
    orphan = repo / "src" / "abandoned.py"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text("def strand():\n    return 1\n", encoding="utf-8")
    before = _dirty(repo)
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(story="STORY-1"), env(), _Agent())

    lanes = [*sub.calls_to("Docs"), *sub.calls_to("Dev"), *sub.calls_to("Qa")]
    assert lanes, sub.calls
    assert all(lane.preexisting == () for lane in lanes), [lane.preexisting for lane in lanes]
    assert not (_on(repo, "story/STORY-1") / "src" / "abandoned.py").exists()
    assert _dirty(repo) == before


def _branch_subjects(repo: Path, branch: str) -> list[str]:
    return subprocess.run(
        ["git", "log", "--format=%s", "--reverse", f"main..{branch}"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.splitlines()


def test_an_epic_run_leaves_one_commit_per_story_on_the_epic_branch(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each passed story folds into one commit, with no merge commit, before the next story starts."""
    repo = epic(count=2)
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(epic=EPIC), env(), _Agent())

    assert _branch_subjects(repo, f"epic/{EPIC}") == ["feat(acme): story STORY-1", "feat(acme): story STORY-2"]
    merges = subprocess.run(
        ["git", "log", "--merges", "--format=%s", f"epic/{EPIC}"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    assert merges == []
    assert not (repo / "src" / "STORY-1.py").exists()


def test_a_story_run_keeps_every_commit_the_story_made(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    _Sub(repo, leftover="notes/{story}.md").install(monkeypatch)

    drive_flow(Coder(story="STORY-1"), env(), _Agent())

    assert len(_branch_subjects(repo, "story/STORY-1")) > 1, _branch_subjects(repo, "story/STORY-1")


def test_a_story_run_leaves_the_operator_checkout_on_its_branch(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The operator's HEAD, branch and uncommitted files are what they were before the run, byte for byte."""
    repo = epic(count=2)
    write(repo / "notes.txt", "mine\n")
    snapshot = _checkout_state(repo)
    _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert _checkout_state(repo) == snapshot


def test_re_verifying_given_up_stories_moves_each_status_to_passed(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The re-verification pass, which produces no diff at all and is still the loop's most valuable work."""
    repo = epic(count=4, status=GAVE_UP)
    sub = _Sub(repo, changes=False).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert sub.calls.count("Dev") == 4, sub.calls
    for n in range(1, 5):
        story = epics_root() / EPIC / "stories" / f"STORY-{n}" / "story.md"
        assert "QA passed" in story.read_text(encoding="utf-8"), story


def test_the_storys_operator_context_stays_out_of_the_repository(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gate file in the epics root stays out of the repository, so it never reads as dirt to the next story's snapshot."""
    repo = epic(count=2)
    context = str(epics_root() / EPIC / "stories/{story}/context.md")
    sub = _Sub(repo, leftover=context).install(monkeypatch)

    result = drive_flow(Coder(), env(), _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("Qa")) == 2, sub.calls
    assert _dirty(repo) == "", _dirty(repo)
    assert Path(context.format(story="STORY-1")).is_file()


def test_an_uncited_leftover_reruns_the_whole_plan_without_another_dev_turn(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A leftover written after QA passed that no book page cites reproves the whole plan, and the dev owner is not called again."""
    repo = epic()
    sub = _Sub(repo, late="src/late.py").install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("Dev")) == 1, sub.calls
    qas = sub.calls_to("Qa")
    assert len(qas) == 2, sub.calls
    assert (qas[0].rerun, qas[1].rerun, qas[1].scope) == (False, True, ()), qas
    assert _output(run_env, check_repos_clean)["clean"] is True
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)


def test_a_leftover_qa_already_passed_over_commits_without_a_rerun(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dirty paths QA saw unchanged go straight to the leftovers commit: no reprove."""
    repo = epic()
    sub = _Sub(repo, leave_dirty=True).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("Qa")) == 1, sub.calls
    assert sub.calls == ["Docs", "Dev", "Qa", "Fix"], sub.calls
    assert _output(run_env, commit_leftovers)["committed"] is True
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)


def test_a_leftover_that_is_only_the_storys_markdown_commits_without_a_rerun(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Story metadata proves nothing new: no second QA, no second dev turn."""
    repo = epic()
    notes = str(epics_root() / EPIC / "stories/{story}/notes.md")
    sub = _Sub(repo, leftover=notes).install(monkeypatch)
    run_env = env()

    result = drive_flow(Coder(), run_env, _Agent())

    assert result.status == "skipped", result
    assert len(sub.calls_to("Dev")) == 1, sub.calls
    assert len(sub.calls_to("Qa")) == 1, sub.calls
    assert _output(run_env, stamp_story_passed)["stamped"] is True
    assert _dirty(repo) == "", _dirty(repo)


def test_a_red_rerun_of_a_leftover_goes_back_to_refix(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The rerun is judged like a red QA: its findings go to the dev owner."""
    repo = epic()
    sub = _Sub(repo, late="src/late.py", qa_statuses=["passed", "refix"]).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert len(sub.calls_to("Qa")) >= 2, sub.calls
    assert sub.calls_to("Qa")[1].rerun is True
    assert len(sub.calls_to("Dev")) >= 2, sub.calls


def test_a_refix_files_qas_findings_and_sends_the_story_back_to_its_dev_owner(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """QA's product findings land on the worklist by `qa`, and the dev owner answers them."""
    repo = epic()

    class _Refixing(_Sub):
        def _qa(self, child: _StubFlow) -> QaFlowResult:
            nth = self.calls.count("Qa")
            finding = QaFinding(
                id="qa-1", target="acme/src/links.py:12", issue="relative url accepted"
            )
            return QaFlowResult(
                status="refix" if nth == 1 else "passed",
                qa=QaResult(status="failed" if nth == 1 else "passed"),
                findings=[finding] if nth == 1 else [],
            )

    sub = _Refixing(repo).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls.count("Dev") == 2, sub.calls
    assert sub.calls.count("Qa") == 2, sub.calls
    filed = [
        it.payload
        for it in work.worklist(run_env.writer.run_dir).items(work.FINDING)
        if it.payload.get("source") == "qa"
    ]
    assert [(f["round"], f["target"]) for f in filed] == [(1, "acme/src/links.py:12")], filed
    second = sub.calls_to("Dev")[1]
    assert second.worklist_dir == str(run_env.writer.run_dir), second


def test_a_book_refix_reaches_the_dev_owner_before_the_scenario_qa_is_handed_off(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A claim the service book proves false goes back to the dev owner, and the scenario QA first runs on the code that answers it."""
    repo = epic()
    sub = _Sub(repo, book_statuses=["refix", "passed"]).install(monkeypatch)
    run_env = env()

    drive_flow(Coder(), run_env, _Agent())

    assert sub.book_calls == ["BookQa", "BookQa"], sub.book_calls
    assert sub.calls.count("Dev") == 2, sub.calls
    assert sub.calls.count("Qa") == 1, sub.calls
    second_dev = [i for i, name in enumerate(sub.calls) if name == "Dev"][1]
    assert sub.calls.index("Qa") > second_dev, sub.calls
    filed = [
        it.payload
        for it in work.worklist(run_env.writer.run_dir).items(work.FINDING)
        if it.payload.get("source") == "qa"
    ]
    assert [f["target"] for f in filed] == ["acme/services/api"], filed


def test_a_finding_still_open_at_commit_is_owned_by_a_follow_up_filed_for_its_cause(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The commit files one follow-up that owns the finding, records the escape, and goes on."""
    repo = epic()

    class _Leaving(_Sub):
        def _dev(self, child: _StubFlow) -> DevOutcome:
            outcome = super()._dev(child)
            held = work.worklist(child.worklist_dir)
            work.file(
                held,
                work.finding_items(child.work_id, "qa", 1, [{"issue": "relative url accepted"}]),
                by="qa",
            )
            return outcome

    sub = _Leaving(repo).install(monkeypatch)
    run_env = env()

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
    """The spec pass runs once, before the first dev turn, and hands its book paths to dev."""
    repo = _booked_epic(epic, write, git)

    class _Refixing(_Sub):
        def _qa(self, child: _StubFlow) -> QaFlowResult:
            nth = self.calls.count("Qa")
            finding = QaFinding(id="qa-1", target="acme/src/links.py:12", issue="bad url")
            return QaFlowResult(
                status="refix" if nth == 1 else "passed",
                qa=QaResult(status="failed" if nth == 1 else "passed"),
                findings=[finding] if nth == 1 else [],
            )

    sub = _Refixing(repo, spec_page="services/app/journeys/x.py").install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls[:4] == ["Docs", "Dev", "Qa", "Dev"], sub.calls
    assert len(sub.calls_to("Docs")) == 1, sub.calls
    paths = ("services/app/journeys/x.py",)
    assert [c.spec_book_paths for c in sub.calls_to("Dev")] == [paths, paths]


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


@pytest.mark.parametrize("status", ["blocked", "failed"])
def test_a_docs_lane_that_does_not_document_the_story_replans_its_epic(
    status: DocsStatus,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The docs lane parks on its own, so what reaches main is a block scoped to the epic."""
    repo = epic(count=2)

    class _BlockingFirst(_Sub):
        def _docs(self, child: _StubFlow) -> DocsResult:
            if child.story == "STORY-1" and self.calls.count("Docs") == 1:
                return DocsResult(status=status, notes=BLOCK_REASON)
            return DocsResult(status="passed", notes="")

    sub = _BlockingFirst(repo).install(monkeypatch)
    agent = _Agent()

    result = drive_flow(Coder(), env(), agent)

    assert result.status == "skipped", result
    assert agent.calls == ["replan-epic"], agent.calls
    assert agent.replans == [BLOCK_REASON], agent.replans
    documented = [c.story for c in sub.calls_to("Docs")]
    assert documented.count("STORY-1") == 2, documented
    assert sub.calls.count("Qa") == 2, sub.calls
    assert "feat(acme): story STORY-1" in _subjects(repo), _subjects(repo)


def test_a_green_story_hands_the_backlog_to_the_fix_flow(
    epic: Callable[..., Path],
    write: Callable[[Path, str], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The drain is one handoff, and it is `Fix` — not a second copy of the loop here."""
    repo = epic()
    write(repo / "docs" / "backlog.md", BACKLOG)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "File one fix")
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()
    agent = _Agent()

    drive_flow(Coder(), run_env, agent)

    assert sub.calls.count("Fix") == 1, sub.calls
    assert agent.calls == [], agent.calls
    assert _output(run_env, prepare_story)["story_slug"] == "STORY-1"
    assert _output(run_env, prepare_story)["story_id"] == "STORY-1"
    assert _output(run_env, check_repos_clean)["clean"] is True
    assert _dirty(repo) == "", _dirty(repo)


def test_the_drain_runs_even_when_the_backlog_is_empty(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The draw is `Fix`'s exit, not this graph's precondition."""
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls.count("Fix") == 1, sub.calls




def test_a_run_killed_in_qa_resumes_on_the_scenario_qa_without_replaying_the_book_lane(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The reason `dev`, `document`, `qa` and `scenario_qa` are four states and not one: a resume hands its parked scope to the first handoff its state makes, so the book lane must not sit in front of the scenario QA's."""
    repo = epic()
    _Sub(repo, explode={"Qa"}).install(monkeypatch)
    run_env = env()
    run_dir = run_env.writer.run_dir

    with pytest.raises(RuntimeError, match="killed during Qa"):
        drive_flow(Coder(), run_env, _Agent())

    checkpoint = parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    resume = read_resume(checkpoint)
    assert resume.state == "scenario_qa", resume
    assert resume.flow == "Coder", resume

    sub = _Sub(repo).install(monkeypatch)
    result = drive_flow(Coder(**resume.inputs), env(run_dir=run_dir), _Agent(), resume)

    assert result.status == "skipped", result
    assert "Dev" not in sub.calls, sub.calls
    assert sub.calls == ["Qa", "Fix"], sub.calls
    assert sub.book_calls == [], sub.book_calls
    assert [c.epic for c in sub.calls_to("Qa")] == [EPIC], "the epic is read back, not carried"
