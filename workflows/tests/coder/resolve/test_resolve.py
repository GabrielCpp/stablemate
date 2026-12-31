from __future__ import annotations

from collections.abc import Callable
import importlib
from pathlib import Path
import sys
from typing import Any
from unittest.mock import patch

import pytest
from _answering import Operator
from _epics import epics_root
from _fakes import StubRunner
from workhorse import control, gates
from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import Continue, Done, Workflow
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow import run as run_mod
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.ladder import AgentRunner
from workhorse.runner.spec import AgentNode

from workhorse_workflows import coder
from workhorse_workflows.coder.resolve.resolution import editable_tool_dirs
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.resolve.value import OperatorResolution
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.kit.schema import schema_block

EPIC = "EPIC-1"
STORY = "STORY-1"
QUESTION = "dev was entered 2 times for STORY-1 and still came back"
DECISION = "keep the url relative"
OPERATOR = "use the staging account"

EPIC_MD = "---\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n### STORY-1\n\n- title: Story One\n"
STORY_MD = (
    "---\nid: STORY-1\ntype: story\n---\n\n# Story One\n\n## Dependencies\n\n(none)\n\n## Fixtures\n\n(none)\n\n"
    "## Context\n\nUsers need a thing.\n\n## Acceptance Criteria\n\n- the thing exists\n"
    "- the thing is fast\n\n## Technical Notes\n\n- the thing is a function\n\n"
    "## Implementation Status\n\n- **Status**: Not started\n"
)


@pytest.fixture
def story(repo: Path, write: Callable[[Path, str], Path]) -> Path:
    write(epics_root() / EPIC / "epic.md", EPIC_MD)
    return write(epics_root() / EPIC / "stories" / STORY / "story.md", STORY_MD)


@pytest.fixture
def item() -> Item:
    return Item(id=STORY, kind="story")


class Resolver:
    def __init__(self, decision: str = "answered", reload: str = "none") -> None:
        self.decision = decision
        self.reload = reload
        self.args: list[dict[str, Any]] = []
        self.add_dirs: list[list[str]] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        values = ctx.as_dict()
        self.args.append(values)
        self.add_dirs.append(list(getattr(node, "add_dirs", ())))
        if self.decision == "answered":
            context = Path(values["story_path"]).parent / "context.md"
            context.write_text(f"STATUS: ANSWERED\n\n## Decision\n\n{DECISION}\n\n## Grounded in\n\n- a page\n", encoding="utf-8")
            return "(scripted)", {
                "decision": "answered",
                "summary": "one line",
                "grounded": ["a page"],
                "reload": self.reload,
            }
        return "(scripted)", {
            "decision": "escalated",
            "summary": "only the operator can say",
            "reload": self.reload,
        }


class Asker(Workflow):
    answers: list[str] = []

    def start(self) -> Continue:
        return Continue(None, self.ask)

    def ask(self) -> Done:
        first = self.handoff(Resolve, ask=QUESTION)
        second = self.handoff(Resolve, ask="and the second question")
        return Done([first, second])


def test_auto_answer_returns_the_decision_text(
    story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    human = Operator(OPERATOR)
    resolver = Resolver()

    with patch.object(pyflow_park, "wait_for_answer", human):
        result = drive_flow(Resolve(ask=Work(item=item, note=QUESTION)), env(), resolver)

    assert result == DECISION
    assert human.gates == []
    assert len(resolver.args) == 1


def test_auto_escalation_parks_and_returns_operator_text(
    story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    human = Operator(OPERATOR)

    with patch.object(pyflow_park, "wait_for_answer", human):
        result = drive_flow(Resolve(ask=Work(item=item, note=QUESTION)), env(), Resolver("escalated"))

    assert len(human.gates) == 1
    assert QUESTION in human.gates[0]
    assert "only the operator can say" in human.gates[0]
    assert OPERATOR in result


def test_operator_mode_takes_no_turn(
    story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    resolver = Resolver()
    human = Operator(OPERATOR)

    with patch.object(pyflow_park, "wait_for_answer", human):
        drive_flow(Resolve(ask=Work(item=item, note=QUESTION), operator_mode="operator"), env(), resolver)

    assert resolver.args == []
    assert len(human.gates) == 1


@pytest.mark.parametrize("mode", ["operator", "auto"])
def test_every_case_of_the_work_is_in_the_question(
    mode: Any, story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    cases = ["STORY-1/case-1: a relative url is saved", "STORY-1/case-2: a lone surrogate is rewritten"]
    human = Operator(OPERATOR)
    resolver = Resolver("escalated")

    with patch.object(pyflow_park, "wait_for_answer", human):
        ask = Work(item=item, note=QUESTION, problems=cases)
        run_env = env()
        drive_flow(Resolve(ask=ask, operator_mode=mode), run_env, resolver)

    assert all(case in human.gates[0] for case in cases), human.gates[0]
    assert all(case in str(told) for told in resolver.args for case in cases), resolver.args
    assert cases[0] not in (run_env.writer.run_dir / "answers.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("earlier", ["", "STATUS: CONSUMED\n\n## Decision\n\nan older answer\n"])
def test_an_answer_below_the_question_comes_back_without_the_question(
    earlier: str, story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    if earlier:
        (story.parent / "context.md").write_text(earlier, encoding="utf-8")

    def below(path: Path, **kwargs: Any) -> None:
        path.write_text(gates.apply_answer(path.read_text(encoding="utf-8"), OPERATOR), encoding="utf-8")

    case = "STORY-1/case-1: a relative url is saved"
    with patch.object(pyflow_park, "wait_for_answer", below):
        ask = Work(item=item, note=QUESTION, problems=[case])
        run_env = env()
        result = drive_flow(Resolve(ask=ask, operator_mode="operator"), run_env, Resolver())

    assert result == OPERATOR
    assert case not in (run_env.writer.run_dir / "answers.md").read_text(encoding="utf-8")


def test_an_operators_answer_is_kept_in_the_run_folder_and_read_by_the_next_question(
    story: Path, item: Item, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    run_env = env()
    answers = run_env.writer.run_dir / "answers.md"
    with patch.object(pyflow_park, "wait_for_answer", Operator(OPERATOR)):
        drive_flow(Resolve(ask=Work(item=item, note=QUESTION), operator_mode="operator"), run_env, Resolver())

    resolver = Resolver()
    drive_flow(Resolve(ask=Work(item=item, note="another question")), run_env, resolver)

    kept = answers.read_text(encoding="utf-8")
    assert OPERATOR in kept and QUESTION in kept and item.id in kept.splitlines()[0]
    assert resolver.args[0]["answers"] == str(answers)
    assert not (story.parent / "decisions.md").exists()


def test_a_question_without_a_work_item_is_kept_in_the_launch_run_folder_one_handoff_down(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    run_env = env()
    resolver = Resolver("escalated")

    with patch.object(pyflow_park, "wait_for_answer", Operator(OPERATOR)):
        result = drive_flow(Asker(), run_env, resolver)

    owner = run_env.writer.run_dir
    assert all(OPERATOR in text for text in result)
    assert OPERATOR in (owner / "answers.md").read_text(encoding="utf-8")
    assert resolver.args[0]["answers"] == ""
    assert resolver.args[1]["answers"] == str(owner / "answers.md")
    assert resolver.args[1]["block_notes"] == "and the second question"


class Middle(Workflow):
    def start(self) -> Continue:
        return Continue(None, self.ask)

    def ask(self) -> Done:
        return Done(self.handoff(Resolve, ask="a question from below the launch"))


class Launch(Workflow):
    def start(self) -> Continue:
        return Continue(None, self.ask)

    def ask(self) -> Done:
        return Done(self.handoff(Middle))


def test_a_question_from_two_handoffs_down_is_kept_in_the_launch_run_folder(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    run_env = env()

    with patch.object(pyflow_park, "wait_for_answer", Operator(OPERATOR)):
        result = drive_flow(Launch(), run_env, Resolver("escalated"))

    launch = run_env.writer.run_dir
    assert OPERATOR in result
    assert OPERATOR in (launch / "answers.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("reload_kind", "expected_core"),
    [("workflow", False), ("core", True)],
)
def test_answered_reload_queues_boundary_request_on_armed_channel(
    reload_kind: str,
    expected_core: bool,
    story: Path,
    item: Item,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    channel = control.FakeChannel()
    control.arm(channel)
    try:
        result = drive_flow(
            Resolve(ask=Work(item=item, note=QUESTION)),
            env(),
            Resolver("answered", reload=reload_kind),
        )
    finally:
        control.arm(None)

    assert result == DECISION
    assert channel.held == (
        control.Request(action=control.RELOAD, at_boundary=True, core=expected_core),
    )


@pytest.mark.parametrize(
    ("decision", "reload_kind"),
    [("answered", "none"), ("escalated", "workflow"), ("escalated", "core")],
)
def test_non_reload_or_escalated_resolution_queues_nothing(
    decision: str,
    reload_kind: str,
    story: Path,
    item: Item,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    channel = control.FakeChannel()
    control.arm(channel)
    try:
        with patch.object(pyflow_park, "wait_for_answer", Operator(OPERATOR)):
            drive_flow(
                Resolve(ask=Work(item=item, note=QUESTION)),
                env(),
                Resolver(decision, reload=reload_kind),
            )
    finally:
        control.arm(None)

    assert channel.held == ()


def test_reload_without_armed_channel_never_mutates_null_channel(
    story: Path,
    item: Item,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    control.arm(None)
    result = drive_flow(
        Resolve(ask=Work(item=item, note=QUESTION)),
        env(),
        Resolver("answered", reload="workflow"),
    )

    assert result == DECISION
    assert control.NULL_CHANNEL.held == ()


def test_resolver_receives_editable_tool_repos_in_args_and_add_dirs(
    story: Path,
    item: Item,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    resolver = Resolver()
    drive_flow(Resolve(ask=Work(item=item, note=QUESTION)), env(), resolver)

    expected_dirs = editable_tool_dirs()
    assert expected_dirs
    for tool_dir in expected_dirs:
        assert tool_dir in resolver.add_dirs[0]
    assert "`ostler`:" in resolver.args[0]["tool_repos"]


def test_resolve_prompt_renders_root_cause_and_reload_contract() -> None:
    node = AgentNode(type="agent", id="owner", prompt="resolve/prompts/resolve-operator.md", timeout=420.0)
    rendered = AgentRunner(backend=NullBackend()).render(
        node,
        {
            "book_root": "/book",
            "tool_repos": "- `ostler`: `/src/ostler/ostler` (repo: `/src`)",
            "result_schema": schema_block(OperatorResolution),
        },
        Path(coder.__file__).parent,
    ).prompt

    assert "Editable tool checkouts" in rendered
    assert "`/src/ostler/ostler`" in rendered
    assert '"reload"' in rendered
    assert '"workflow"' in rendered
    assert '"core"' in rendered


_PROBE_FLOW = '''
from __future__ import annotations

from pathlib import Path
from typing import Any

from probe_lib import value
from workhorse.pyflow import Continue, Done, Workflow
from workhorse.pyflow.registry import Registry
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder


class Child(Workflow):
    def start(self) -> Continue:
        return Continue(None, self.step)

    def step(self) -> Continue | Done:
        log = story_folder.launch_run_folder(self.run_dir) / "versions.log"
        prev = log.read_text(encoding="utf-8") if log.exists() else ""
        log.write_text(f"{prev}{value.VERSION}\\n", encoding="utf-8")
        if value.VERSION != "v3-passing":
            return Continue(
                None,
                self.operator,
                question=f"tool returned {value.VERSION}",
                state="step",
            )
        return Done(value.VERSION)

    def operator(self, question: str, state: str) -> Continue:
        self.handoff(Resolve, ask=question)
        return Continue(None, getattr(self, state))


class Parent(Workflow):
    def start(self) -> Done:
        return Done(self.handoff(Child))


workflow = Registry("probe", package="workhorse_workflows.coder")
workflow.add_blueprints(blueprint)
workflow.add_flows(main=Parent)
workflow.entry = Parent
'''


def test_nested_handoff_reload_re_enters_blocked_step_and_loops_until_green(
    tmp_path: Path,
    repo: Path,
) -> None:
    src = tmp_path / "src"
    pkg = src / "reloadable_resolve_probe"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "flow.py").write_text(_PROBE_FLOW, encoding="utf-8")
    lib = src / "probe_lib"
    lib.mkdir(parents=True)
    (lib / "__init__.py").write_text("", encoding="utf-8")
    value_file = lib / "value.py"
    value_file.write_text('VERSION = "v1"\n', encoding="utf-8")

    questions: list[str] = []
    upgrades = {"v1": "v2-fixed", "v2-fixed": "v3-passing"}

    def agent(node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        values = ctx.as_dict()
        note = values["block_notes"]
        questions.append(note)
        current = note.rsplit(" ", 1)[-1]
        next_version = upgrades[current]
        value_file.write_text(f'VERSION = "{next_version}"\n', encoding="utf-8")
        context = Path(values["story_path"]).parent / "context.md"
        context.write_text(
            f"STATUS: ANSWERED\n\n## Decision\n\nupgraded tool to {next_version}\n\n## Grounded in\n\n- probe_lib\n",
            encoding="utf-8",
        )
        return "(scripted)", {
            "decision": "answered",
            "summary": f"upgraded tool to {next_version}",
            "grounded": ["probe_lib/value.py:1"],
            "reload": "workflow",
        }

    saved_modules = {
        name: mod
        for name, mod in sys.modules.items()
        if name in {"workhorse_workflows", "ostler"}
        or name.startswith(("workhorse_workflows.", "ostler."))
    }
    sys.path.insert(0, str(src))
    importlib.invalidate_caches()
    channel = control.FakeChannel()
    control.arm(channel)
    try:
        registry = importlib.import_module("reloadable_resolve_probe.flow").workflow
        writer = ArtifactWriter("probe", tmp_path / "runs", run_id="loop")
        run_env = RunEnv(
            writer=writer,
            workflow_dir=Path(coder.__file__).parent,
            session_id_path=writer.run_dir / ".session_id",
            config=RunConfig(),
            nodes=registry.nodes,
            agent_runner=StubRunner(agent),
        )
        wf = registry.entry()
        result = run_mod._drive_reloadable(wf, run_env, None, registry=registry, writer=writer)
    finally:
        control.arm(None)
        if str(src) in sys.path:
            sys.path.remove(str(src))
        for prefix in ("reloadable_resolve_probe", "probe_lib", "workhorse_workflows", "ostler"):
            for name in [m for m in sys.modules if m == prefix or m.startswith(prefix + ".")]:
                del sys.modules[name]
        sys.modules.update(saved_modules)

    assert result == "v3-passing"
    assert questions == ["tool returned v1", "tool returned v2-fixed"]
    assert (writer.run_dir / "versions.log").read_text(encoding="utf-8").splitlines() == [
        "v1",
        "v2-fixed",
        "v3-passing",
    ]
    assert channel.held == ()
