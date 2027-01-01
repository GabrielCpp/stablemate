"""Prompt rendering and reload-loop tests for Resolve."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

from _fakes import StubRunner
from workhorse import control
from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import run as run_mod
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.ladder import AgentRunner
from workhorse.runner.spec import AgentNode

from workhorse_workflows import coder
from workhorse_workflows.coder.resolve.value import OperatorResolution
from workhorse_workflows.kit.schema import schema_block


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
