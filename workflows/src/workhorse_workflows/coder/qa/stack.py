"""The QA stack a run brings up, runs a plan against and tears down: the nodes dev and QA both call."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal

from ostler.environments import spec

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import StackBuilds, StackCopy, StackStatus, StackTarget, StackTornDown
from workhorse_workflows.kit import find_book_root
from workhorse_workflows.kit.qa import runner as _qa_runner

TEARDOWN_STATES: dict[str, Literal["yes", "no", "skipped"]] = {
    "yes": "yes",
    "no": "no",
    "skipped": "skipped",
}


@blueprint.node
def stack_target(
    logger: logging.Logger,
    story: str = "",
    lease: str = "",
    repo_dir: str = "",
    services: list[str] | None = None,
) -> StackTarget:
    """The stack copies this story's QA runs against: one per stack its services' books sit beside."""
    root = find_book_root(repo_dir)
    folders = _qa_runner.stack_folders(repo_dir, services or [])
    copies: list[StackCopy] = []
    for near, names in folders.items():
        parts = Path(near).relative_to(root / spec.BOOKS_DIR).parts if near and len(folders) > 1 else ()
        name = _qa_runner.copy_lease(lease, *parts) if parts else lease
        env = _qa_runner.stack_env(root, near=near, lease=name, repo_dir=repo_dir, services=names)
        copies.append(StackCopy(near=near, lease=name, services=names, env=env))
        logger.info("QA stack for %s: near=%s lease=%s services=%s", story, near or "(none)", name or "(none)", ", ".join(names))
    return StackTarget(copies=copies)


@blueprint.node
def stack_builds(logger: logging.Logger, repo_dir: str = "") -> StackBuilds:
    """The services of the books' stacks that build from a path the code checkout lacks."""
    problems = _qa_runner.stack_build_problems(repo_dir)
    logger.info("stack builds: %d problem(s)", len(problems))
    return StackBuilds(problems=problems)


@blueprint.node
def ensure_stack(logger: logging.Logger, stack: StackTarget, repo_dir: str = "") -> StackStatus:
    """Bring up each stack copy the run holds, or adopt one already serving, and stop at the first that fails."""
    status = StackStatus(ready="unneeded")
    for held in stack.copies:
        brought = _qa_runner.ensure_stack(logger, repo_dir=repo_dir, near=held.near, lease=held.lease, services=held.services)
        if brought.ready == "no":
            return brought
        if status.ready == "unneeded":
            status = brought
    return status


@blueprint.node
def hold_copy(logger: logging.Logger, stack: StackTarget, repo_dir: str = "") -> bool:
    """Name this run as the holder of its copies, so a resumed run is not reclaimed mid-play."""
    held = [_qa_runner.hold_copy(repo_dir=repo_dir, lease=held.lease) for held in stack.copies if held.near or held.env]
    logger.info("QA stack copies held by this run: %d of %d", sum(held), len(held))
    return all(held)


@blueprint.node
def release_copy(logger: logging.Logger, stack: StackTarget, repo_dir: str = "") -> StackTornDown:
    """Tear down this run's copies of a per-run stack, so the next pass builds the code it QAs."""
    torn: list[Literal["yes", "no", "skipped"]] = []
    notes: list[str] = []
    for held in stack.copies:
        outcome = _qa_runner.release_copy(logger, repo_dir=repo_dir, near=held.near, lease=held.lease, services=held.services)
        if outcome is None:
            torn.append("skipped")
            continue
        torn.append(TEARDOWN_STATES.get(str(outcome.data.get("torn_down") or outcome.status or "no"), "no"))
        notes.append(outcome.message)
        logger.info("QA stack copy %s teardown: %s", held.lease, torn[-1])
    if not notes:
        return StackTornDown(torn_down="skipped", notes="The stack is shared, so it stays serving.")
    return StackTornDown(torn_down="no" if "no" in torn else "yes" if "yes" in torn else "skipped", notes="\n".join(notes))


__all__ = [
    "TEARDOWN_STATES",
    "ensure_stack",
    "hold_copy",
    "release_copy",
    "stack_target",
]
