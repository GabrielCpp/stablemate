"""The QA stack a run brings up, runs a plan against and tears down: the nodes dev and QA both call."""
from __future__ import annotations

import logging
from typing import Literal

from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.schemas.qa import (
    QaPlanRun,
    StackBuilds,
    StackStatus,
    StackTarget,
    StackTornDown,
)
from workhorse_workflows.kit import find_book_package, find_book_root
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
    """The book whose stack this story's QA runs against, and the copy *lease* names there."""
    root = find_book_root(repo_dir)
    near = _qa_runner.story_near(root, services or (), find_book_package(repo_dir)) if story else ""
    env = _qa_runner.stack_env(root, near=near, lease=lease, repo_dir=repo_dir)
    logger.info("QA stack for %s: near=%s lease=%s", story, near or "(none)", lease or "(none)")
    return StackTarget(near=near, lease=lease, env=env)


@blueprint.node
def stack_builds(logger: logging.Logger, repo_dir: str = "") -> StackBuilds:
    """The services of the books' stacks that build from a path the code checkout lacks."""
    problems = _qa_runner.stack_build_problems(repo_dir)
    logger.info("stack builds: %d problem(s)", len(problems))
    return StackBuilds(problems=problems)


@blueprint.node
def ensure_stack(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
) -> StackStatus:
    """Bring the durable QA stack up (or adopt one already serving) before the runner."""
    return _qa_runner.ensure_stack(
        logger, repo_dir=repo_dir, near=near, lease=lease
    )


@blueprint.node
def hold_copy(
    logger: logging.Logger,
    repo_dir: str = "",
    lease: str = "",
) -> bool:
    """Name this run as the holder of its copy, so a resumed run is not reclaimed mid-play."""
    held = _qa_runner.hold_copy(repo_dir=repo_dir, lease=lease)
    logger.info("QA stack copy %s held by this run: %s", lease or "(none)", held)
    return held


@blueprint.node
def release_copy(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
) -> StackTornDown:
    """Tear down this run's copy of a per-run stack, so the next pass builds the code it QAs."""
    outcome = _qa_runner.release_copy(
        logger, repo_dir=repo_dir, near=near, lease=lease
    )
    if outcome is None:
        return StackTornDown(torn_down="skipped", notes="The stack is shared, so it stays serving.")
    torn = TEARDOWN_STATES.get(
        str(outcome.data.get("torn_down") or outcome.status or "no"), "no"
    )
    logger.info("QA stack copy %s teardown: %s", lease, torn)
    return StackTornDown(torn_down=torn, notes=outcome.message)


@blueprint.node
def run_qa_plan(
    logger: logging.Logger,
    spec_dir: str = "",
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
    only: list[str] | None = None,
    label: str | None = None,
) -> QaPlanRun:
    """Execute the QA plan through ostler and normalize its four-state outcome."""
    return _qa_runner.run_qa_plan(
        logger,
        spec_dir=spec_dir,
        repo_dir=repo_dir,
        only=only,
        near=near,
        lease=lease,
        label=label,
    )


__all__ = [
    "TEARDOWN_STATES",
    "ensure_stack",
    "hold_copy",
    "release_copy",
    "run_qa_plan",
    "stack_target",
]
