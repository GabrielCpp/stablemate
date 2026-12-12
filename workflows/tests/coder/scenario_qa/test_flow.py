"""End-to-end tests for the scenario QA subflow: the owner turn, the run that checks it, and Resolve."""
from __future__ import annotations

import hashlib
import json
import logging
import subprocess
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse import inbox
from workhorse.artifacts import ArtifactWriter
from workhorse.cli.inbox import INBOX_FILE
from workhorse.pyflow import Done, Workflow, WorkflowFailed
from workhorse.pyflow.driver import read_resume
from workhorse.pyflow.engine import RunEnv
from workhorse.records import parse_checkpoint
from workhorse.runner.failure import TurnDeadlineExceeded

from ostler import Ostler
from ostler.qa import QaOutcome

from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.proof import proof as proof_module
from workhorse_workflows.coder.scenario_qa.scenario_qa import ScenarioQa
from workhorse_workflows.coder.scenario_qa.run import plan as qa_nodes
from workhorse_workflows.coder.scenario_qa.run import regression as regression_nodes
from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.coder.scenario_qa.run.plan import QA_SCRATCH_DIRNAME
from workhorse_workflows.kit.qa import evidence as qa_evidence_mod
from workhorse_workflows.kit.qa import runner as qa_runner_mod
from _epics import epics_root
import _epics

STORY = "STORY-1"
EPIC = "EPIC-1"


def spec_dir() -> Path:
    """The story's spec folder under this test's artifacts dir."""
    return _epics.spec_dir(STORY)

STORY_REL = f"{EPIC}/stories/{STORY}"
CONTEXT_REL = f"{STORY_REL}/context.md"

EPIC_MD = """---
title: Epic One
status: active
---

# Epic One

## Stories

### STORY-1

- title: Story One
"""

STORY_MD = """---
id: STORY-1
type: story
services: [app]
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

API_SERVICE: dict[str, Any] = {
    "repo": "api",
    "path": ".",
    "type": "go",
    "plan_file": "plan-api.md",
}

WEB_SERVICE: dict[str, Any] = {
    "repo": "web",
    "path": ".",
    "type": "web-app",
    "plan_file": "plan-web.md",
}

DRAFT_SCENARIO = "the-thing-exists"

QA_PLAN = '''from ostler_qa import Qa, plan, scenario, target

plan(run_id="qa-story", story="the-story")
api = target("api")


@scenario(target=api, mechanism="live", covers=["ac:1"])
def the_thing_exists(qa: Qa) -> None:
    """The thing exists."""
    qa.check("it exists", True)
'''




@pytest.fixture
def docs(
    repo: Path,
    write: Callable[[Path, str], Path],
    write_json: Callable[[Path, Any], Path],
) -> Path:
    """The docs repo: one epic, one built story, and the plan the dev phase left behind."""
    write(epics_root() / EPIC / "epic.md", EPIC_MD)
    write(epics_root() / STORY_REL / "story.md", STORY_MD)
    write(repo / "services" / "app" / "service.py", "SERVICE = 1\n")
    write_json(
        repo / spec_dir() / "plan-context.json", {"story": STORY, "services": [API_SERVICE]}
    )
    return repo


@pytest.fixture
def web(
    tmp_path: Path,
    docs: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    write_json: Callable[[Path, Any], Path],
    name_workspace: Callable[[dict[str, Path]], None],
) -> Path:
    """A real `web` repo that declares a journey suite, and a plan that names it."""
    write_json(
        docs / spec_dir() / "plan-context.json", {"story": STORY, "services": [WEB_SERVICE]}
    )
    root = tmp_path / "ws"
    path = root / "web"
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    write(path / "agents.yml", "services:\n  web-app: {regression: 'run-journeys'}\n")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "Initial commit")
    git(path, "commit", "-q", "--allow-empty", "-m", f"feat: seed\n\nStory: {STORY}")
    name_workspace({"web": path})
    return path




class _Ostler:
    """ostler's QA lint and run subcommands and its artifact vetter, scripted at the process edge."""

    def __init__(
        self,
        *,
        fail_runs: int = 0,
        plan_invalid: int = 0,
        plan_invalid_passes: tuple[int, ...] = (),
        plan_invalid_stuck: bool = False,
        vet_problems: list[str] | None = None,
        blocked_problems: list[str] | None = None,
        block_runs: int = 0,
        scenarios: tuple[dict[str, Any], ...] = (),
    ) -> None:
        self.fail_runs = fail_runs
        self.block_runs = block_runs
        self.scenarios = scenarios
        self.blocked_problems = blocked_problems
        self.plan_invalid = plan_invalid
        self.plan_invalid_passes = plan_invalid_passes
        self.plan_invalid_stuck = plan_invalid_stuck
        self.vet_problems = vet_problems or []
        self.runs = 0
        self.plan_lints = 0
        self.vets = 0
        self.only: list[list[str] | None] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> _Ostler:
        """Stand in for the `Ostler` the nodes construct, in every module that does."""
        for module in (qa_nodes, qa_runner_mod, qa_evidence_mod):
            monkeypatch.setattr(module, "Ostler", self._session)
        return self

    def _session(self, root: Path | str | None = None, **kwargs: Any) -> _Session:
        return _Session(self, root, **kwargs)

    def _blocked(self, problems: list[str]) -> QaOutcome:
        return QaOutcome(
            ok=False,
            message="QA run blocked",
            status="blocked",
            data={"status": "blocked", "problems": problems, "notes": "QA run blocked"},
        )

    def write_run(self, spec: Path, status: str) -> None:
        """The artifacts `ostler qa run` leaves behind, which the evidence gate reads."""
        run_id = f"run-{self.runs}"
        qa = spec / "qa"
        qa.mkdir(parents=True, exist_ok=True)
        (qa / "qa-run.ndjson").write_text(
            "".join(json.dumps(record) + "\n" for record in self._assert_records(status)),
            encoding="utf-8",
        )
        (qa / "run-manifest.json").write_text(
            json.dumps({"runId": run_id, "artifacts": []}), encoding="utf-8"
        )
        (spec / "qa-evidence.json").write_text(
            json.dumps(
                {
                    "runId": run_id,
                    "overall": "pass" if status == "passed" else "fail",
                    "qa_run_log": "qa/qa-run.ndjson",
                    "criteria": [],
                    "obligations": [],
                }
            ),
            encoding="utf-8",
        )
        (spec / "qa-report.md").write_text(
            f"# QA report\n\n<!-- run: {run_id} status: {status} -->\n", encoding="utf-8"
        )

    def _assert_records(self, status: str) -> list[dict[str, Any]]:
        """The per-assertion records of this run, labelled by scenario when there are any."""
        scenarios = self.scenarios[min(self.runs, len(self.scenarios)) - 1] if self.scenarios else {}
        if not scenarios:
            results = ["PASS", "PASS"] if status == "passed" else ["PASS", "FAIL"]
            return [{"kind": "assert", "result": r} for r in results]
        return [
            {
                "kind": "assert",
                "id": f"{name}-{n}",
                "scenario": name,
                "result": "FAIL" if n <= int(outcome.get("failures", 0)) else "PASS",
            }
            for name, outcome in scenarios.items()
            for n in range(1, int(outcome.get("assertions", 1)) + 1)
        ]



class _Session(Ostler):
    """One `Ostler(...)` a node constructed, answering out of the script it was given."""

    def __init__(self, script: _Ostler, root: Path | str | None = None, **kwargs: Any) -> None:
        super().__init__(root, **kwargs)
        self.script = script


    def qa_lint(self, plan_file: str | Path) -> QaOutcome:
        self.script.plan_lints += 1
        assert Path(plan_file).is_file(), f"the plan turn wrote no {plan_file}"
        if (
            self.script.plan_lints <= self.script.plan_invalid
            or self.script.plan_lints in self.script.plan_invalid_passes
        ):
            step = 3 if self.script.plan_invalid_stuck else self.script.plan_lints
            return QaOutcome(
                ok=False,
                message="plan lint failed",
                status="invalid",
                data={"notes": f"step {step} names no assertion"},
            )
        return QaOutcome(ok=True, message="QA plan lint passed.", data={})


    def qa_run(
        self,
        plan_file: str | Path,
        *,
        spec: str | Path | None = None,
        stop_on_fail: bool = False,
        only: list[str] | None = None,
        label: str | None = None,
    ) -> QaOutcome:
        script = self.script
        script.runs += 1
        script.only.append(only)
        if script.runs <= script.block_runs:
            return script._blocked(["target 'web' requires the Playwright Python package"])
        if script.blocked_problems is not None:
            return script._blocked(list(script.blocked_problems))
        status = "failed" if script.runs <= script.fail_runs else "passed"
        script.write_run(Path(str(spec)), status)
        data: dict[str, Any] = {
            "status": status,
            "notes": f"run {script.runs} reported {status}",
        }
        if script.scenarios:
            data["scenarios"] = script.scenarios[min(script.runs, len(script.scenarios)) - 1]
        return QaOutcome(ok=status == "passed", message=str(data["notes"]), data=data,
                         status=status)


    def artifact_vet(self, kind: str, spec: str | Path) -> QaOutcome:
        self.script.vets += 1
        problems = list(self.script.vet_problems)
        status = "problems" if problems else "clean"
        return QaOutcome(
            ok=not problems,
            message="\n".join(problems) or f"{kind}: clean",
            status=status,
            data={"kind": kind, "path": str(spec), "status": status, "problems": problems},
        )


@pytest.fixture
def ostler(monkeypatch: pytest.MonkeyPatch) -> Callable[..., _Ostler]:
    """Install a scripted ostler; the default one passes every gate it is asked about."""

    def _install(**kwargs: Any) -> _Ostler:
        return _Ostler(**kwargs).install(monkeypatch)

    return _install


class _Suite:
    """The declared journey command, scripted."""

    def __init__(self, *, fail_runs: int = 0) -> None:
        self.fail_runs = fail_runs
        self.calls: list[str] = []

    def __call__(self, command: str, cwd: Path, timeout: int) -> regression_nodes._Outcome:
        self.calls.append(command)
        if len(self.calls) <= self.fail_runs:
            return regression_nodes._Outcome(1, "FAIL journeys/login.spec.ts › logs a user in\n")
        return regression_nodes._Outcome(0, "12 passed\n")


class _Agent:
    """The QA owner's turn and the resolver, scripted on the axes the flow branches on."""

    def __init__(
        self,
        docs: Path,
        *,
        statuses: tuple[str, ...] = ("passed",),
        findings: list[dict[str, str]] | None = None,
        claims: tuple[str, ...] = (),
        explode_at: int = 0,
        touch: Path | None = None,
        cut: tuple[str, ...] = (),
    ) -> None:
        self.cut = set(cut)
        self.nodes: list[Any] = []
        self.kwargs: list[dict[str, Any]] = []
        self.docs = docs
        self.statuses = statuses
        self.findings = findings or []
        self.claims = claims
        self.explode_at = explode_at
        self.touch = touch
        self.calls: list[str] = []
        self.args: list[dict[str, Any]] = []
        self.dirs: list[list[str]] = []
        self.powers: list[str | None] = []
        self.timeouts: list[Any] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        data = ctx.as_dict()
        self.calls.append(stem)
        self.args.append(data)
        self.dirs.append(list(node.add_dirs or []))
        self.powers.append(node.power)
        self.timeouts.append(node.timeout)
        nth = self.counts()[stem]
        self.nodes.append(node)
        self.kwargs.append(kwargs)
        if stem in self.cut:
            self.cut.discard(stem)
            raise TurnDeadlineExceeded(stem, node.deadline, node.deadline + 1.0)
        if stem == "qa-story" and nth == self.explode_at:
            raise RuntimeError(f"killed during {stem} turn {nth}")
        handler = getattr(self, f"_{stem.replace('-', '_')}")
        return f"(scripted) {node.prompt}", handler(data, nth)

    def counts(self) -> Counter[str]:
        return Counter(self.calls)

    def args_for(self, stem: str) -> list[dict[str, Any]]:
        return [a for s, a in zip(self.calls, self.args, strict=True) if s == stem]

    def _qa_story(self, data: dict[str, Any], nth: int) -> dict[str, Any]:
        """Plan unless one stands, and return the scripted verdict."""
        status = self.statuses[min(nth, len(self.statuses)) - 1]
        if status == "blocked":
            return {
                "status": "blocked",
                "notes": f"the QA turn needs a credential this run does not hold (turn {nth})",
            }
        if self.touch is not None:
            self.touch.write_text("fixed\n", encoding="utf-8")
        if not data["standing_plan"]:
            (Path(data["spec_dir"]) / "qa_plan.py").write_text(QA_PLAN, encoding="utf-8")
        return {
            "status": status,
            "notes": f"owner turn {nth}",
            "findings": self.findings if status == "findings" else [],
            "proved_scenarios": list(self.claims),
        }


PRODUCT_FINDING: dict[str, str] = {
    "id": "copy-link",
    "target": "acme/src/links.py:12",
    "issue": "the copied link drops the share token",
    "repair": "keep the token when the link is built",
}

_STUCK = {"copy-link": {"status": "failed", "assertions": 9, "failures": 1}}


class _Parked(Exception):
    """Raised by the Resolve stand-in to stop a run right at its question."""


class _Resolve:
    """A `Resolve` that records each question it is asked and answers one canned text, or stops the run."""

    def __init__(self) -> None:
        self.answer = "Use the staging bucket."
        self.park = False
        self.asked: list[Work] = []
        outer = self

        class Resolve(Workflow):
            ask: Any = None
            operator_mode: str = ""

            def start(self) -> Done:
                outer.asked.append(self.ask)
                if outer.park:
                    raise _Parked
                return Done(outer.answer)

        self.flow = Resolve


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> _Resolve:
    stand_in = _Resolve()
    monkeypatch.setattr(proof_module, "Resolve", stand_in.flow)
    return stand_in


def _work(item: str = STORY, kind: str = "story", **payload: Any) -> Work:
    """The work item the subflow is handed."""
    return Work(item=Item(id=item, kind=kind, payload=payload))


def _output(run_env: RunEnv, node: Any) -> dict[str, Any]:
    """A node's recorded output — the artifact, not the return value the flow saw."""
    path = run_env.writer.run_dir / node.__name__ / "output.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_one_clean_pass_spends_one_owner_turn(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The owner plans and passes, and the run's own rerun clears every gate first try."""
    okf = ostler()
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert result.defects == []
    assert agent.calls == ["qa-story"], agent.calls
    assert agent.args[0]["standing_plan"] is False
    assert agent.args[0]["report"] == ""
    assert (okf.runs, okf.vets) == (1, 1)
    assert (docs / spec_dir() / "qa-evidence.json").is_file()
    assert (docs / spec_dir() / "qa" / "qa-run.ndjson").is_file()


def test_a_story_that_cannot_be_resolved_fails_the_run_without_spending_a_turn(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """An unresolvable story is a defect in whatever asked for this slug, and fails as one."""
    okf = ostler()
    agent = _Agent(docs)

    with pytest.raises(WorkflowFailed, match="no story path"):
        drive_flow(ScenarioQa(work=_work("")), env(), agent)

    assert agent.calls == []
    assert okf.runs == 0


def test_the_owner_turn_is_granted_only_the_repos_the_plan_touches(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The owner runs at high power with no wall clock, over the story's repos only."""
    ostler()
    agent = _Agent(docs)
    run_env = env()

    drive_flow(ScenarioQa(work=_work()), run_env, agent)

    expected = _output(run_env, resolve_impl_context)["affected_repo_paths"]
    assert expected == [str(docs)], expected
    assert agent.dirs == [expected], agent.dirs
    assert agent.powers == ["high"], agent.powers


def test_the_owner_is_told_the_plan_s_shared_packages_then_the_check_set_s_without_repeats(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    check_set: Any,
) -> None:
    """Plan-declared shared directories come first, and a directory both name is listed once."""
    ostler()
    run_env = env()
    agent = _Agent(docs)
    check_set.shared = ["acme::packages/shared/auth", "acme::packages/shared/auth", "acme::lib"]

    drive_flow(ScenarioQa(work=_work()), run_env, agent)

    (call,) = check_set.calls
    assert call["story_id"] == STORY, call
    (turn,) = agent.args_for("qa-story")
    impl = _output(run_env, resolve_impl_context)
    assert turn["shared_packages"] == list(
        dict.fromkeys([*impl["shared_packages"], "acme::packages/shared/auth", "acme::lib"])
    ), turn["shared_packages"]
    assert turn["shared_packages"][-2:] == ["acme::packages/shared/auth", "acme::lib"]


def test_a_blocked_owner_asks_resolve_and_resumes_with_the_answer(
    docs: Path,
    ostler: Callable[..., _Ostler],
    resolve: _Resolve,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The answer Resolve gives goes back into the owner's session as its operator context."""
    ostler()
    agent = _Agent(docs, statuses=("blocked", "passed"))

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story", "qa-story"], agent.calls
    (asked,) = resolve.asked
    assert "needs a credential" in asked.note, asked
    assert agent.args_for("qa-story")[1]["operator_context"] == "Use the staging bucket."


def test_a_qa_turn_cut_at_its_deadline_asks_resolve_and_resumes_on_the_same_session(
    docs: Path,
    ostler: Callable[..., _Ostler],
    resolve: _Resolve,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    ostler()
    agent = _Agent(docs, cut=("qa-story",))

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story", "qa-story"], agent.calls
    (asked,) = resolve.asked
    assert "ran out of its 3 h" in asked.note, asked
    assert "Its session is kept" in asked.note, asked
    first, second = agent.kwargs
    assert first["session_chain"] == second["session_chain"] != ""
    assert second["resume_session"] is True
    assert agent.args_for("qa-story")[1]["operator_context"] == "Use the staging bucket."
    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 10800.0


def test_turn_minutes_sets_the_owner_deadline(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    ostler()
    agent = _Agent(docs)

    drive_flow(ScenarioQa(work=_work(), turn_minutes=7), env(), agent)

    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 420.0


def test_an_invalid_plan_goes_back_to_the_owner_before_anything_runs(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The validation refusal is the next turn's report, and the repaired plan then stands."""
    okf = ostler(plan_invalid=1)
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["qa-story"] == 2, agent.counts()
    assert "names no assertion" in agent.args[1]["report"]
    assert agent.args[1]["standing_plan"] is True
    assert okf.runs == 1, okf.runs


def test_a_passing_scored_run_passes_with_no_dry_run_ledger_on_disk(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The scored run is the verdict: a scenario the owner names as proved, with no scratch log, does not hold the story back."""
    okf = ostler()
    agent = _Agent(docs, claims=(DRAFT_SCENARIO,))

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["qa-story"] == 1, agent.counts()
    assert okf.runs == 1, okf.runs
    assert not (Path(agent.args[0]["spec_dir"]) / QA_SCRATCH_DIRNAME / DRAFT_SCENARIO).exists()


def test_a_failed_run_with_findings_sends_them_back_as_a_refix(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """QA never fixes the product: a proved defect is the dev owner's, carried in the result."""
    okf = ostler(fail_runs=99)
    agent = _Agent(docs, statuses=("findings",), findings=[PRODUCT_FINDING])

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "refix", result
    assert [d.payload["summary"] for d in result.defects] == [
        f"{PRODUCT_FINDING['target']}: {PRODUCT_FINDING['issue']}"
    ], result.defects
    assert [d.payload["cause"] for d in result.defects] == [PRODUCT_FINDING["repair"]]
    assert agent.calls == ["qa-story"], agent.calls
    assert okf.runs == 1, okf.runs


def test_a_failed_run_with_no_finding_goes_back_with_its_failing_scenarios(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The next turn's worklist is the failing set itself, not a paragraph describing it."""
    okf = ostler(fail_runs=1, scenarios=(_STUCK, {}))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.args[0]["failed_scenarios"] == []
    assert agent.args[1]["failed_scenarios"] == [
        {"id": "copy-link", "failed_assertions": ["copy-link-1"]}
    ], agent.args[1]["failed_scenarios"]
    assert "returned no finding" in agent.args[1]["report"]
    assert okf.runs == 2, okf.runs


def test_findings_beside_a_passing_run_go_back_as_unproved(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A finding stands only when a scenario fails on it."""
    okf = ostler()
    agent = _Agent(docs, statuses=("findings", "passed"), findings=[PRODUCT_FINDING])

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert result.defects == []
    assert "unproved findings" in agent.args[1]["report"]
    assert okf.runs == 2, okf.runs


def test_a_run_names_its_copy_with_what_a_container_name_takes() -> None:
    """The story id and the run id, joined, lowercased, and stripped of anything Docker refuses."""
    assert qa_runner_mod.copy_lease("PRED-01X", "20261010-1-ab") == "pred-01x-20261010-1-ab"
    assert qa_runner_mod.copy_lease("", "_Run 1") == "run-1"


def test_a_shared_stack_outlives_the_run(docs: Path) -> None:
    """With no per-run environment, the stack other runs adopt is never torn down at the end."""
    log = logging.getLogger("test")

    released = qa_nodes.release_copy(log, str(docs), lease="story-1-run")

    assert released.torn_down == "skipped", released


def test_the_run_releases_the_copy_it_named_when_it_finishes(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The lease is the run's, and the release at the end uses that same lease."""
    ostler()
    run_env = env()

    drive_flow(ScenarioQa(work=_work()), run_env, _Agent(docs))

    digest = hashlib.sha256(str(run_env.writer.run_dir).encode()).hexdigest()[:12]
    lease = _output(run_env, qa_nodes.stack_target)["lease"]
    assert lease == qa_runner_mod.copy_lease("qa", digest), lease
    assert _output(run_env, qa_nodes.release_copy)["torn_down"] == "skipped"
    assert (run_env.writer.run_dir / qa_nodes.hold_copy.__name__).is_dir()


def test_two_runs_of_one_story_hold_different_copies(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    ostler()
    first, second = env(name="first"), env(name="second")

    drive_flow(ScenarioQa(work=_work()), first, _Agent(docs))
    drive_flow(ScenarioQa(work=_work()), second, _Agent(docs))

    leases = [_output(run_env, qa_nodes.stack_target)["lease"] for run_env in (first, second)]
    assert leases[0] != leases[1], leases


def test_evidence_the_vetter_keeps_refusing_asks_resolve_on_the_fourth_write(
    docs: Path,
    ostler: Callable[..., _Ostler],
    resolve: _Resolve,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A pass the evidence gate cannot verify is never believed, however many turns it takes."""
    ostler(vet_problems=["the report cites no evidence"])
    agent = _Agent(docs)
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert agent.counts() == {"qa-story": 3}, agent.counts()
    (asked,) = resolve.asked
    assert "write was entered 3 times" in asked.note, asked


def test_a_dev_target_reports_findings_and_passes_with_no_defects(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """In dev the product is someone else's, so the story passes and the owner files nothing."""
    ostler(fail_runs=99)
    agent = _Agent(docs, statuses=("findings",), findings=[PRODUCT_FINDING])

    result = drive_flow(ScenarioQa(work=_work(), target_env="dev"), env(), agent)

    assert result.status == "passed", result
    assert result.defects == [], result.defects
    assert agent.calls == ["qa-story"], agent.calls


def test_a_dev_target_still_passes_a_green_story(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The green half of the same arm."""
    ostler()
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work(), target_env="dev"), env(), agent)

    assert result.status == "passed", result
    assert result.defects == []
    assert agent.args[0]["target_env"] == "dev"


def test_a_dropped_operator_note_buys_exactly_one_re_qa(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """Reading the inbox consumes it, so the second pass finds nothing and finishes."""
    okf = ostler()
    run_env = env()
    inbox.append(
        run_env.writer.run_dir / INBOX_FILE,
        id="note-1",
        body="The empty state still says 'TODO'.",
        at="2024-01-01T00:00:00+00:00",
    )
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), run_env, agent)

    assert result.status == "passed", result
    assert agent.counts()["qa-story"] == 2, agent.counts()
    assert okf.runs == 2, okf.runs
    assert "TODO" in agent.args[1]["report"]
    messages = inbox.all_messages(run_env.writer.run_dir / INBOX_FILE)
    assert len(messages) == 1, messages
    assert messages[0].reply, messages


def test_a_failing_journey_suite_goes_back_to_the_owner_and_the_story_is_re_qad(
    docs: Path,
    web: Path,
    ostler: Callable[..., _Ostler],
    monkeypatch: pytest.MonkeyPatch,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A regression repair is a code change, so the primary QA evidence is recaptured."""
    okf = ostler()
    suite = _Suite(fail_runs=1)
    monkeypatch.setattr(regression_nodes, "_run", suite)
    agent = _Agent(docs)
    run_env = env()

    result = drive_flow(ScenarioQa(work=_work()), run_env, agent)

    assert result.status == "passed", result
    assert agent.counts()["qa-story"] == 2, agent.counts()
    assert "regression suites" in agent.args[1]["report"]
    assert suite.calls == ["run-journeys", "run-journeys"], suite.calls
    assert okf.runs == 2, okf.runs
    assert _output(run_env, resolve_impl_context)["affected_repo_paths"] == [str(docs), str(web)]


def test_a_stack_that_will_not_come_up_is_the_owners_to_repair(
    docs: Path,
    ostler: Callable[..., _Ostler],
    monkeypatch: pytest.MonkeyPatch,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The failing step's message reaches the owner, and the check brings the stack up again."""
    ostler()
    results = [
        QaOutcome(ok=False, message="service api-test is not running"),
        QaOutcome(ok=True, message="stack up", data={"entry_url": "http://x"}),
    ]
    monkeypatch.setattr(qa_runner_mod.leases, "up", lambda *a, **k: results.pop(0))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story"], agent.calls
    assert "stack.yml" in agent.args[0]["report"]
    assert "service api-test is not running" in agent.args[0]["report"]
    assert results == [], "the stack was never brought up a second time"


def test_no_stack_file_is_unneeded_not_a_runbook_refusal(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A book with no `ops/stack.yml` reaches the owner with nothing to repair and nothing to boot."""
    ostler()
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story"], agent.calls
    assert agent.args[0]["report"] == ""


def test_a_standing_valid_plan_is_handed_to_the_owner_to_adopt(
    docs: Path,
    ostler: Callable[..., _Ostler],
    write: Callable[[Path, str], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A `qa_plan.py` that lints is the plan, and the owner is told so."""
    ostler()
    write(docs / spec_dir() / "qa_plan.py", QA_PLAN)
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.args[0]["standing_plan"] is True


def test_the_lane_runs_standalone_with_no_plan_context(
    docs: Path,
    ostler: Callable[..., _Ostler],
    monkeypatch: pytest.MonkeyPatch,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """QA against someone else's checkout: no dev lane ran, so there is no `plan-context.json`."""
    (docs / spec_dir() / "plan-context.json").unlink()
    ostler()
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story"], agent.calls


def test_a_run_killed_mid_repair_resumes_on_the_owner_turn_with_its_report(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The lap's report and count round-trip through the checkpoint."""
    okf = ostler(fail_runs=1)
    run_env = env()
    run_dir = run_env.writer.run_dir

    with pytest.raises(RuntimeError, match="killed during qa-story turn 2"):
        drive_flow(ScenarioQa(work=_work()), run_env, _Agent(docs, explode_at=2))

    checkpoint = parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    resume = read_resume(checkpoint)
    assert resume.state == "write", resume
    assert "returned no finding" in resume.params["work"]["problems"][0], resume.params

    agent = _Agent(docs)
    result = drive_flow(ScenarioQa(**resume.inputs), env(run_dir=run_dir), agent, resume)

    assert result.status == "passed", result
    assert agent.calls == ["qa-story"], agent.calls
    assert okf.runs == 2, okf.runs


FIXTURE_PAGE = "docs/services/web-app/fixtures/well-stocked.md"


def _red(sid: str, *causes: str) -> dict[str, Any]:
    """One failed scenario whose failed checks carry the causes ostler gave them."""
    checks = [
        {
            "label": f"{sid} check {n}",
            "expected": "true",
            "actual": "false",
            "cause": cause,
            "precondition": FIXTURE_PAGE,
        }
        for n, cause in enumerate(causes, 1)
    ]
    return {sid: {"status": "failed", "assertions": 9, "failures": 1, "failed_checks": checks}}


def test_a_scenario_past_its_wall_clock_ceiling_asks_resolve(
    docs: Path,
    ostler: Callable[..., _Ostler],
    resolve: _Resolve,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    overran = {"copy-link": {"status": "failed", "assertions": 9, "failures": 1, "overran": True}}
    okf = ostler(fail_runs=1, scenarios=(overran, {}))
    agent = _Agent(docs)
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert agent.calls == ["qa-story"], agent.calls
    (asked,) = resolve.asked
    assert "copy-link" in asked.note, asked
    assert "wall-clock ceiling" in asked.note and "60 minutes" in asked.note, asked
    assert "too long" in asked.note and "hangs" in asked.note, asked
    assert okf.runs == 1, okf.runs


def test_an_environment_red_asks_resolve_without_a_refix(
    docs: Path,
    ostler: Callable[..., _Ostler],
    resolve: _Resolve,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A fixture that cannot start says nothing about the product or the book."""
    okf = ostler(fail_runs=1, scenarios=(_red("copy-link", "environment", "app"),))
    agent = _Agent(docs)
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert agent.calls == ["qa-story"], agent.calls
    (asked,) = resolve.asked
    assert "the QA environment" in asked.note, asked
    assert "copy-link check 1" in asked.note and FIXTURE_PAGE in asked.note, asked
    assert okf.runs == 1, okf.runs


@pytest.mark.parametrize("cause", ["book", "arrangement"])
def test_a_book_side_red_goes_back_to_the_owner_to_repair_the_book(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    cause: str,
) -> None:
    """A scenario that never reached its claim is the book's to repair, not a finding."""
    okf = ostler(fail_runs=1, scenarios=(_red("copy-link", cause), {}))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    report = agent.args[1]["report"]
    assert "Check: the book" in report and FIXTURE_PAGE in report, report
    assert "returned no finding" not in report, report
    assert agent.args[1]["failed_scenarios"] == [
        {"id": "copy-link", "failed_assertions": ["copy-link-1"]}
    ], agent.args[1]["failed_scenarios"]
    assert okf.runs == 2, okf.runs


def test_a_product_red_goes_to_dev_as_a_finding_named_for_its_scenario(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A claim that failed on a held condition reaches the developer on the next lap."""
    okf = ostler(fail_runs=99, scenarios=(_red("copy-link", "app"),))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "refix", result
    (found,) = result.defects
    assert "copy-link check 1" in found.payload["summary"], found
    assert agent.calls == ["qa-story"], agent.calls
    assert okf.runs == 1, okf.runs


def test_a_product_red_beside_a_book_red_goes_to_dev_first(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The defect reaches the builder now, and the book's repair waits for the next QA."""
    scenarios = {**_red("copy-link", "app"), **_red("share-link", "book")}
    ostler(fail_runs=99, scenarios=(scenarios,))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "refix", result
    assert len(result.defects) == 1 and "copy-link" in result.defects[0].payload["summary"], result.defects
    assert agent.calls == ["qa-story"], agent.calls


def test_an_unattributed_red_is_still_the_owner_s_to_classify(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """With no side named, the owner reads the failure and decides whose it is."""
    ostler(fail_runs=1, scenarios=(_red("copy-link", "unattributed"), {}))
    agent = _Agent(docs)

    result = drive_flow(ScenarioQa(work=_work()), env(), agent)

    assert result.status == "passed", result
    report = agent.args[1]["report"]
    assert "returned no finding" in report and "copy-link" in report, report
    assert "Check: the book" not in report, report


def test_a_qa_run_never_creates_docs_services(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    ostler()

    result = drive_flow(ScenarioQa(work=_work()), env(), _Agent(docs))

    assert result.status == "passed", result
    assert not (docs / "docs" / "services").exists()
    assert not (docs / spec_dir() / "qa-okf-context.json").exists()


def test_a_passed_scenario_qa_commits_what_it_left_before_it_returns(
    docs: Path,
    ostler: Callable[..., _Ostler],
    git: Callable[..., subprocess.CompletedProcess],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The subflow commits what its owner wrote before it returns, so the story owner finds a clean tree."""
    ostler()
    git(docs, "add", "-A")
    git(docs, "commit", "-qm", "chore(acme): the story and its plan")
    left = docs / "qa-left.txt"

    result = drive_flow(ScenarioQa(work=_work()), env(), _Agent(docs, touch=left))

    assert result.status == "passed", result
    assert git(docs, "status", "--porcelain").stdout == ""
    assert git(docs, "ls-files", "--error-unmatch", left.name).returncode == 0


def test_a_follow_up_is_proven_on_the_repair_it_names(
    docs: Path,
    ostler: Callable[..., _Ostler],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    ostler()
    agent, work = _Agent(docs), _work(f"{STORY}/follow-up-1", listing.FOLLOW_UP, story=STORY, title="the copied link keeps its token")
    result = drive_flow(ScenarioQa(work=work), env(), agent)

    assert result.status == "passed", result
    assert agent.args[0]["criteria"] == ["the copied link keeps its token"], agent.args[0]["criteria"]
