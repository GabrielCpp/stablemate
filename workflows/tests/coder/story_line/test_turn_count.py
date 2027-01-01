"""What one story costs in agent turns, with the real build, the real check and the real review."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.launch.command import workflow
from workhorse_workflows.coder.qa import qa as qa_flow
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.story_line import story_line as coder_main
from workhorse_workflows.coder.work_item import work
from coder.dev.conftest import CheckSetStandIn, CopyStandIn, check_set, copies
from coder.qa.test_flow import JUDGED, TEST_FILE, TEST_TEXT, _Book, _defect, _Stack, affected_report, book, stack
from coder.story_line.stubs import _Sub

__all__ = ["book", "check_set", "copies", "stack"]

UNMET = {"criterion": 1, "verdict": "unmet", "evidence": "no such option", "target": "src/thing.py:1"}


class _Pair:
    """The builder and the checker, scripted. The checker finds one defect when `defect` is set, and the builder repairs it."""

    def __init__(self, defect: bool, expected: list[str]) -> None:
        self.defect = defect
        self.expected = expected
        self.turns: list[str] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        self.turns.append(stem)
        assert self.turns == self.expected[: len(self.turns)], ctx.as_dict()["report"]
        root = Path(node.cwd)
        spec = Path(ctx.as_dict()["spec_dir"])
        return f"(scripted) {node.prompt}", self._check(root) if stem == "review" else self._build(root, spec)

    def _build(self, root: Path, spec: Path) -> dict[str, Any]:
        spec.mkdir(parents=True, exist_ok=True)
        (spec / "plan.md").write_text("# Plan\n", encoding="utf-8")
        rel = "fixed.txt" if (root / TEST_FILE).exists() else "src/thing.py"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("built\n", encoding="utf-8")
        for argv in (["add", rel], ["commit", "-qm", f"feat: build {rel}\n\nStory: STORY-1"]):
            subprocess.run(["git", *argv], cwd=root, check=True, capture_output=True)
        return {"status": "ready", "notes": "built"}

    def _check(self, root: Path) -> dict[str, Any]:
        if not self.defect or (root / "fixed.txt").exists():
            return JUDGED
        (root / TEST_FILE).parent.mkdir(parents=True, exist_ok=True)
        (root / TEST_FILE).write_text(TEST_TEXT, encoding="utf-8")
        return JUDGED | {"verdicts": [UNMET, JUDGED["verdicts"][1]], "defects": [_defect(root, target="src/thing.py:1")]}


@pytest.mark.parametrize(
    ("defect", "turns"),
    [(False, ["dev-build", "review"]), (True, ["dev-build", "review", "dev-build", "review"])],
    ids=["clean", "one-defect"],
)
def test_a_story_takes_a_build_and_a_review_and_one_fix_only_for_a_defect(
    defect: bool,
    turns: list[str],
    booked: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    check_set: CheckSetStandIn,
    copies: CopyStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    book(plans={"services.app": affected_report(only=["ListThings"])})
    _Sub(booked).install(monkeypatch)
    monkeypatch.setattr(coder_main, "Dev", Dev)
    monkeypatch.setattr(coder_main, "Qa", Qa)
    monkeypatch.setattr(coder_main, "Review", Review)
    agent = _Pair(defect, turns)
    stood_in = {name: getattr(qa_flow, name) for name in ("stack_target", "ensure_stack", "hold_copy", "release_copy")}
    nodes = workflow.override(check_copies=copies.node, resolve_check_set=check_set.node, **stood_in)
    run_env = replace(env(), nodes=nodes)

    drive_flow(Coder(), run_env, agent)

    assert agent.turns == turns, agent.turns
    [story] = work.worklist(run_env.writer.run_dir).items("story")
    assert story.status == "done", story
