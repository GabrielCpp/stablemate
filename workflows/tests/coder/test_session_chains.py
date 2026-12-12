"""Direct-state tests for repair-loop conversations and routing policy."""
from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from workhorse.pyflow import NodeNotRunError

from workhorse_workflows.coder.shared.conversation import opening_phase, story_chain
from workhorse_workflows.coder.spec import Spec
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.qa import qa_workflow as qa_workflow_module
from workhorse_workflows.coder.qa.scenario_qa import ScenarioQa
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.coder.qa.nodes import stack_target
from workhorse_workflows.coder.role.turn_limit import owner_profile
from workhorse_workflows.coder.book_qa.nodes import covered_services
from workhorse_workflows.coder.shared.schemas.book_qa import CoveredServices
from workhorse_workflows.coder.shared.schemas.qa import StackTarget, StackTornDown

STORY = "STORY-1"


class _Reached(Exception):
    """Raised by the scripted turn: the call under test has been observed."""


class _Spy:
    """What a state asked for, without the run that would normally supply it."""

    def __init__(self) -> None:
        self.turns: list[dict[str, Any]] = []
        self.resets: list[str] = []
        self.open_chains: set[str] | None = None

    def output(self, node: Any) -> Any:
        """What `Workflow.output` resolves to here: a book that is there, and a stack target holding no copy."""
        if node is stack_target:
            return StackTarget()
        if node is covered_services:
            return CoveredServices()
        raise NodeNotRunError(f"{node} has not run")

    def session_id(self, key: str) -> str:
        """What `chain_session(key)` reports: the chain name itself stands in for an id."""
        if self.open_chains is None:
            return key
        return key if key in self.open_chains else ""

    def call(
        self,
        node: Any,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        span_kind: str = "",
    ) -> Any:
        """Run a deterministic node directly when a state needs its rendered value."""
        return node(logging.getLogger("test"), *args, **kwargs)


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Spy:
    """Replace the two engine seams on both flows, plus the helpers that need a run."""
    seen = _Spy()

    def fake_agent(self: Any, prompt: str, **kwargs: Any) -> Any:
        seen.turns.append({"prompt": prompt, **kwargs})
        raise _Reached(prompt)

    def fake_reset(self: Any, key: str) -> None:
        seen.resets.append(key)

    def fake_require_engine(self: Any) -> Any:
        return SimpleNamespace(
            session_id=seen.session_id,
            output=seen.output,
            call=seen.call,
            run_dir=tmp_path,
        )

    for flow in (ScenarioQa,):
        monkeypatch.setattr(flow, "agent", fake_agent)
        monkeypatch.setattr(flow, "reset_session", fake_reset)
        monkeypatch.setattr(flow, "logger", property(lambda _: logging.getLogger("test")))
        monkeypatch.setattr(flow, "_require_engine", fake_require_engine)
    monkeypatch.setattr(ScenarioQa, "_dirs", lambda _: [])
    monkeypatch.setattr(ScenarioQa, "_owner_args", lambda *a, **k: {})
    monkeypatch.setattr(qa_workflow_module, "release_copy", lambda _log, *_a, **_k: StackTornDown(torn_down="skipped"))
    return seen


def _qa() -> ScenarioQa:
    flow = ScenarioQa(work=Work(item=Item(id=STORY, kind="story")))
    flow._ctx = SimpleNamespace(story_slug=STORY, story_id="", story_path="", spec_dir="", qa_dir="", story_services=[], worktree="")
    return flow




def test_every_lane_names_the_same_conversation_without_being_handed_anything(
    spy: _Spy, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The key is derived from the story slug, and that is the whole transport."""
    seeded: list[tuple[str, str]] = []
    story_md = tmp_path / "story.md"
    story_md.write_text("# Story\n", encoding="utf-8")
    spec_dir = tmp_path / "specs" / STORY
    ctx = SimpleNamespace(
        story_slug=STORY, story_id="", story_path=str(story_md), spec_dir=str(spec_dir), qa_dir="",
        story_services=[], worktree="",
    )
    for flow_cls in (ScenarioQa,):
        monkeypatch.setattr(
            flow_cls,
            "seed_session",
            lambda _self, key, sid: seeded.append((key, sid)),
        )
        monkeypatch.setattr(
            flow_cls,
            "call",
            lambda _self, node, *a, **k: ctx,
        )

    flow = _qa()
    flow.setup()
    assert story_chain(flow.ctx.story_slug) == f"story:{STORY}"

    assert seeded == []


def test_no_lane_takes_a_session_id_as_a_parameter(spy: _Spy) -> None:
    """A `Workflow` field is settable from outside with `--params`, and a lane pointed at a conversation from outside answers out of that conversation's memory rather than from the tree in front of it."""
    for flow_cls in (Spec, ScenarioQa, Dev):
        assert "session_id" not in flow_cls.model_fields




def test_every_qa_turn_continues_the_story_s_own_owner_conversation(spy: _Spy) -> None:
    """A repair turn already knows what the last turn planned, ran and audited."""
    with pytest.raises(_Reached):
        _qa().write(work=Work(item=Item(id=STORY, kind="story"), problems=["the dry runs do not pass"]))

    turn = spy.turns[0]
    assert turn["session"] == f"qa:{STORY}"
    assert turn["power"] == "high"
    assert turn["timeout"] == 10800.0 and turn["deadline"] == 10800.0
    assert turn["profile"] == owner_profile("qa")
    assert spy.resets == []


def test_a_passed_qa_ends_its_owner_conversation(spy: _Spy) -> None:
    """The next entry QAs a tree that has moved, so it starts from the tree."""
    _qa()._retire("passed")

    assert spy.resets == [f"qa:{STORY}"]
    assert f"story:{STORY}" not in spy.resets


def test_a_refix_keeps_the_owner_conversation_for_the_recheck(spy: _Spy) -> None:
    """The owner rechecks the dev owner's fix knowing what it proved before."""
    _qa()._retire("refix")

    assert spy.resets == []


def test_an_empty_session_has_no_opening_phase() -> None:
    assert opening_phase({"plan": ""}, "") == ""


def test_a_session_no_phase_ran_on_has_no_opening_phase() -> None:
    assert opening_phase({"plan": "sess-1", "build": "sess-1"}, "sess-2") == ""


def test_the_first_phase_on_a_session_opens_it() -> None:
    ledger = {"plan": "sess-1", "build": "sess-1", "review": "sess-1"}

    assert opening_phase(ledger, "sess-1") == "plan"


def test_a_phase_moved_to_a_new_session_opens_that_session() -> None:
    ledger = {"plan": "sess-1", "build": "sess-1", "review": "sess-2"}

    assert opening_phase(ledger, "sess-2") == "review"
