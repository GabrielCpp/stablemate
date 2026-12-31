"""The half of an operator gate that tries to answer the block before parking on it."""
from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import sysconfig
from types import ModuleType
from typing import Any, ClassVar

import ostler
import workhorse
from workhorse import control, gates
from workhorse.pyflow import AgentTimeout, Workflow
from workhorse._vendor.stablemate_core import books

import workhorse_workflows
from workhorse_workflows.coder.role.turn_limit import cut_notes
from workhorse_workflows.coder.resolve.value import OperatorAnswer, OperatorResolution
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit import find_book_package, find_book_root, find_repo_root


RESOLVER_POWER = "max"

_TOOL_MODULES: tuple[tuple[str, ModuleType], ...] = (
    ("ostler", ostler),
    ("workhorse_workflows", workhorse_workflows),
    ("workhorse", workhorse),
)


def _env_dirs() -> tuple[Path, ...]:
    paths = sysconfig.get_paths()
    return tuple(
        Path(p).resolve()
        for key in ("purelib", "platlib", "stdlib", "platstdlib")
        if (p := paths.get(key))
    )


def _git_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def editable_tool_repos() -> list[tuple[str, Path, Path]]:
    """Editable checkouts as `(name, source_dir, repo_root)` for tooling imported outside stdlib and site-packages."""
    env_dirs = _env_dirs()
    found: list[tuple[str, Path, Path]] = []
    for name, module in _TOOL_MODULES:
        origin = getattr(module, "__file__", None)
        if not origin:
            continue
        source = Path(origin).resolve().parent
        if any(source.is_relative_to(directory) for directory in env_dirs):
            continue
        found.append((name, source, _git_root(source)))
    return found


def editable_tool_dirs() -> list[str]:
    """Deduplicated repository roots for editable tooling packages this run imports."""
    return list(dict.fromkeys(str(repo) for _, _, repo in editable_tool_repos()))


def _tool_repos_text() -> str:
    entries = editable_tool_repos()
    if not entries:
        return "(none — installed as non-editable packages)"
    return "\n".join(
        f"- `{name}`: `{source}` (repo: `{repo}`)"
        for name, source, repo in entries
    )


def request_reload(flow: Workflow, result: OperatorResolution) -> None:
    """Queue a boundary reload on the armed control channel when an answered resolution edited tooling or workflow code."""
    if result.decision != "answered" or result.reload == "none":
        return
    channel = control.armed()
    if channel is control.NULL_CHANNEL:
        flow.logger.warning(
            "resolver requested a %s reload, but no control channel is armed",
            result.reload,
        )
        return
    channel.arrive(
        control.Request(
            action=control.RELOAD,
            at_boundary=True,
            core=result.reload == "core",
        )
    )
    flow.logger.info(
        "queued a %s reload at the next state boundary so the blocked step reruns on the new code",
        result.reload,
        extra={"activity": True},
    )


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
        answers: str = "",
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
                args=resolver_args(self, block_kind=block_kind, notes=notes, story=story, answers=answers),
            )
        except AgentTimeout as exc:
            return ResolverCut(f"{notes}\n\n{cut_notes('The resolver turn', exc)}")


def resolver_args(
    flow: Workflow,
    *,
    block_kind: str,
    notes: str,
    story: StoryPaths | None = None,
    answers: str = "",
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
        "answers": answers,
        "tool_repos": _tool_repos_text(),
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
    "editable_tool_dirs",
    "editable_tool_repos",
    "product_dir",
    "read_gate",
    "request_reload",
    "resolver_args",
]
