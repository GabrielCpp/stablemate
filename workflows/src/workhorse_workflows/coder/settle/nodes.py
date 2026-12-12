"""The nodes settle calls: the lock, one sweep and the report."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse import control
from workhorse._vendor.stablemate_core.clock import SYSTEM_CLOCK
from workhorse_workflows.coder.settle import lock
from workhorse_workflows.coder.settle.sweep import sweep
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.shared.schemas.settle import LockResult, SettleReport, SweepResult


POLL_S = 5.0
WAIT_S = 60.0


def lock_held(*_args: object, **_kwargs: object) -> LockResult:
    """`take_lock` — the lock is free and this run holds it."""
    return LockResult(held=True)


@blueprint.node(stub=lock_held)
def take_lock(logger: logging.Logger, workspace: str, run: str) -> LockResult:
    """Take the workspace's settle lock, waiting a minute for the run that holds it."""
    holder = lock.take(workspace, run)
    if not holder:
        return LockResult(held=True)
    logger.info("waiting for settle in run %s", holder)
    state = {"holder": holder}

    def free() -> bool:
        state["holder"] = lock.take(workspace, run)
        return not state["holder"]

    control.wait_until(free, timeout=WAIT_S, clock=SYSTEM_CLOCK, tick=POLL_S)
    return LockResult(held=not state["holder"], holder=state["holder"])


@blueprint.node
def sweep_deliveries(
    logger: logging.Logger,
    repo_dir: str = "",
    workspace: str = "",
    launch: bool = False,
    own_runs: list[str] | None = None,
    blocked: list[str] | None = None,
    answers: dict[str, str] | None = None,
) -> SweepResult:
    """Settle every delivery of the workspace once: hold, catch up, retire."""
    return sweep(logger, repo_dir, workspace, launch, list(own_runs or []), list(blocked or []), dict(answers or {}))


@blueprint.node
def write_report(
    logger: logging.Logger,
    run_dir: str,
    workspace: str,
    lines: dict[str, str],
    order: list[str],
) -> SettleReport:
    """Log one line per delivery and write them to the run's `settle-report.md`."""
    body = [f"{branch} {lines[branch]}" for branch in order if branch in lines]
    for line in body:
        logger.info("settle: %s", line)
    path = Path(run_dir) / "settle-report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(body) + ("\n" if body else ""), encoding="utf-8")
    return SettleReport(lines=lines, order=order, path=str(path))


@blueprint.node
def release_lock(logger: logging.Logger, workspace: str, run: str) -> LockResult:
    """Release the settle lock this run holds."""
    lock.release(workspace, run)
    return LockResult()


__all__ = ["release_lock", "sweep_deliveries", "take_lock", "write_report", "lock_held"]
