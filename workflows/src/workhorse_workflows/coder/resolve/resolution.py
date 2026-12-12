"""The half of an operator gate that tries to answer the block before parking on it."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from workhorse.pyflow import AgentTimeout, Workflow
from workhorse._vendor.stablemate_core import books

from workhorse_workflows.coder.role.turn_limit import cut_notes
from workhorse_workflows.coder.resolve.value import OperatorResolution
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit import find_book_package, find_book_root, find_repo_root
import logging
from workhorse import gates
from workhorse_workflows.coder.resolve.value import OperatorAnswer


RESOLVER_POWER = "max"


@dataclass(frozen=True)
class ResolverCut:
    """A resolver turn that ran out of time or went quiet, with the block's notes and what cut it."""

    notes: str


class Resolving(Workflow):
    """The base of a flow whose blocks go to the resolver turn before the operator."""

    ENGINE_WORKTREE: ClassVar[bool] = False

    @property
    def _turn_s(self) -> float:
        """The wall-clock allowance of one turn of this flow, in seconds."""
        raise NotImplementedError

    def _resolver_turn(
        self,
        *,
        block_kind: str,
        notes: str,
        add_dirs: list[str],
        story: StoryPaths | None = None,
        decisions: str = "",
    ) -> OperatorResolution | ResolverCut:
        """Run the resolver turn on a block, or report it cut with the notes the operator should read."""
        try:
            return self.agent(
                "resolve/prompts/resolve-operator.md",
                returns=OperatorResolution,
                power=RESOLVER_POWER,
                timeout=self._turn_s,
                deadline=self._turn_s,
                add_dirs=add_dirs,
                args=resolver_args(self, block_kind=block_kind, notes=notes, story=story, decisions=decisions),
            )
        except AgentTimeout as exc:
            return ResolverCut(f"{notes}\n\n{cut_notes('The resolver turn', exc)}")


def resolver_args(
    flow: Workflow,
    *,
    block_kind: str,
    notes: str,
    story: StoryPaths | None = None,
    decisions: str = "",
) -> dict[str, str]:
    """The template arguments a `resolve/prompts/resolve-operator.md` turn takes."""
    ident: StoryPaths | Any = story if story is not None else flow.ctx
    repo_dir = flow.active_repo_dir()
    return {
        "story_path": ident.story_path,
        "spec_dir": ident.spec_dir,
        "book_root": str(find_book_root(repo_dir)),
        "service_package": find_book_package(repo_dir),
        "service_books": str(find_book_root(repo_dir) / books.package_folder(find_book_package(repo_dir))),
        "product_dir": str(product_dir(repo_dir)),
        "block_kind": block_kind,
        "block_notes": notes,
        "decisions": decisions,
        "result_schema": schema_block(OperatorResolution),
    }


def product_dir(repo_dir: str) -> Path:
    """The folder of this run's product pages: the repository's `product/` when it keeps its book, else its product folder in the artifacts folder."""
    return books.product_folder(find_repo_root(repo_dir)) or find_book_root(repo_dir) / "product"


def answered(flow: Workflow, result: OperatorResolution, block_kind: str) -> bool:
    """Did the resolver settle the block itself, and say what settled it?"""
    if result.decision != "answered":
        return False
    flow.logger.info(
        "the %s block was resolved from what is already written down — %s%s",
        block_kind,
        result.summary or "no summary given",
        (
            f" (grounded in: {'; '.join(result.grounded)}"
            + (f", recorded as {result.record}" if result.record else "")
            + ")"
            if result.grounded
            else " — WITH NO GROUNDING CITED, which the prompt requires; check this one"
        ),
        extra={"activity": True},
    )
    return True


ANSWERED = "ANSWERED"


CONSUMED = "CONSUMED"


def read_gate(logger: logging.Logger, gate: Path) -> OperatorAnswer:
    """Take the operator's answer off the gate file at `gate` and consume it."""
    if not gate.exists():
        logger.warning("no operator context at %s — treating the block as unanswered", gate)
        return OperatorAnswer()

    content = gate.read_text(encoding="utf-8")
    if gates.status_of(content) == ANSWERED:
        gate.write_text(gates.set_status(content, CONSUMED), encoding="utf-8")
        logger.info("consumed the operator's answer in %s", gate)

    scope = "epic" if gates.scope_of(content) == "epic" else "story"
    return OperatorAnswer(answered=True, scope=scope, content=content)


__all__ = [
    "RESOLVER_POWER",
    "ResolverCut",
    "Resolving",
    "answered",
    "product_dir",
    "resolver_args",
    "read_gate",
]
