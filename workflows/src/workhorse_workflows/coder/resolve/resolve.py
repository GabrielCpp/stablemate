"""One question in, one answer out: the resolver turn first, then the operator."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import Await, Continue, Done
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.resolve.resolution import (
    ResolverCut,
    Resolving,
    answered,
    editable_tool_dirs,
    read_gate,
    request_reload,
)
from workhorse_workflows.coder.resolve.escalation import compose_escalation, escalation
from workhorse_workflows.coder.role.turn_limit import HUMAN_MODES, TURN_MINUTES, turn_seconds
from workhorse_workflows.coder.resolve.value import OperatorResolution
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.work_item.story import (
    prepare_story,
    resolve_workspace_dirs,
    workspace_dirs,
)
from workhorse_workflows.coder.work_item import Work, epic_of, story_of

BLOCK_KIND = "owner"
ANSWERS = "answers.md"
_DECISION = re.compile(r"^## Decision\s*\n(.*?)(?=^## |\Z)", re.DOTALL | re.MULTILINE)


def _decision_text(context: Path, fallback: str) -> str:
    """The `## Decision` section the resolver wrote into the context file, else its one-line summary."""
    if not context.exists():
        return fallback
    found = _DECISION.findall(context.read_text(encoding="utf-8"))
    return found[-1].strip() if found else fallback


def _answer_text(content: str, asked: str) -> str:
    """What the operator wrote below the question `asked`, else the whole file, which an operator may have rewritten."""
    question = asked.partition("\n")[2].strip()
    if not question:
        return content.strip()
    return content.rpartition(question)[2].strip() or content.strip()


class Resolve(Resolving):
    """Answer a question from the standing decisions, and park for the operator when none settles it."""

    ask: Work | str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _question(self) -> str:
        return self.ask.note if isinstance(self.ask, Work) else self.ask

    @property
    def _evidence(self) -> str:
        """The question with every case found against the work, the newest last."""
        cases = self.ask.problems if isinstance(self.ask, Work) else []
        if not cases:
            return self._question
        listed = "\n".join(f"- {case}" for case in cases)
        return f"{self._question}\n\nThe cases found so far, the newest last:\n\n{listed}"

    @property
    def _answers(self) -> Path:
        return story_folder.launch_run_folder(self.run_dir) / ANSWERS

    def setup(self) -> StoryPaths:
        """Resolve the story the question is about; a question with no story is kept in the launch run's folder."""
        self.call(resolve_workspace_dirs)
        story = StoryPaths()
        if isinstance(self.ask, Work):
            story = self.call(prepare_story, story_of(self.ask.item), epic_of(self.ask.item))
        if story.story_path:
            return story
        return story.model_copy(update={"story_path": str(story_folder.launch_run_folder(self.run_dir) / "ask.md")})

    def start(self) -> Continue:
        """Try the resolver turn in `auto` mode, and go straight to the operator in any other."""
        if self.operator_mode in HUMAN_MODES:
            return Continue(None, self.park)
        return Continue(None, self.decide)

    def decide(self) -> Continue | Done:
        """Run one resolver turn: a settled question is answered, the rest parks with what it found."""
        self.logger.info("resolving a question", extra={"activity": True})
        result = self._resolver_turn(
            block_kind=BLOCK_KIND,
            notes=self._evidence,
            add_dirs=list(dict.fromkeys([*workspace_dirs(self), *editable_tool_dirs()])),
            story=self.ctx,
            answers=str(self._answers) if self._answers.exists() else "",
        )
        if isinstance(result, ResolverCut):
            return Continue(result, self.park, cut=result.notes)
        if answered(self, result, BLOCK_KIND):
            request_reload(self, result)
            return Done(_decision_text(story_folder.story_context_path(self.ctx.story_path), result.summary))
        return Continue(result, self.park, resolution=result)

    def park(self, resolution: OperatorResolution | None = None, cut: str = "") -> Await:
        """Write the gate and wait for the operator's answer."""
        gate = escalation(
            self,
            block_kind=BLOCK_KIND,
            where="the owner's question",
            notes=f"{cut}\n\n{self._evidence}" if cut else self._evidence,
            result=resolution,
            story=self.ctx,
        )
        return Await(story_folder.story_context_path(self.ctx.story_path), gate.body, self.answer)

    def answer(self) -> Done:
        """Keep the operator's answer in the run's folder, and give it back."""
        said = read_gate(self.logger, story_folder.story_context_path(self.ctx.story_path))
        answer = _answer_text(said.content, self.output(compose_escalation).body)
        record = self._answers
        head = self._question.strip().splitlines()[0] if self._question.strip() else ""
        about = f"{self.ctx.story_id}: " if self.ctx.story_id else ""
        entry = f"## {date.today().isoformat()}: {about}{head}\n\n{self._question.strip()}\n\n{answer}\n"
        held = record.read_text(encoding="utf-8") if record.exists() else ""
        record.write_text(f"{held}\n{entry}" if held else entry, encoding="utf-8")
        return Done(answer)


__all__ = ["Resolve"]
