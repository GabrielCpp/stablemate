"""The nodes settle calls: the lock, one sweep, the questions it leaves and the report."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse import control
from workhorse._vendor.stablemate_core.clock import SYSTEM_CLOCK
from workhorse_workflows.coder.settle import lock, questions
from workhorse_workflows.coder.settle.deliveries import code_folders
from workhorse_workflows.coder.settle.sweep import sweep
from workhorse_workflows.coder.shared import stubs
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.delivery import CI, set_flag
from workhorse_workflows.coder.shared.schemas.settle import (
    Asked,
    CiSettled,
    CiTarget,
    LockResult,
    SettleReport,
    SweepResult,
)

POLL_S = 5.0
WAIT_S = 60.0


@blueprint.node(stub=stubs.lock_held)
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
) -> SweepResult:
    """Settle every delivery of the workspace once: hold, catch up, retire."""
    return sweep(logger, repo_dir, workspace, launch, list(own_runs or []), list(blocked or []))


@blueprint.node
def ask_conflict(
    logger: logging.Logger, workspace: str, branch: str, repo: str, files: list[str], notes: str = ""
) -> Asked:
    """Write the question a blocked replay leaves for the operator."""
    path = questions.gate_path(workspace, "conflict", branch, repo)
    questions.ask(path, f"asked: {repo} conflict in {', '.join(files)}", notes)
    logger.info("%s: %s conflict in %s needs an answer", branch, repo, ", ".join(files))
    return Asked(gate=str(path))


@blueprint.node
def consume_gate(logger: logging.Logger, gate: str) -> Asked:
    """Remove a question settle has used the answer of."""
    if gate:
        questions.consume(Path(gate))
    return Asked()


@blueprint.node
def clear_ci(
    logger: logging.Logger, repo_dir: str = "", workspace: str = "", targets: list[CiTarget] | None = None
) -> CiSettled:
    """Drop the pending-CI flag of each branch whose CI came back."""
    folders = {folder.name: folder for folder in code_folders(repo_dir, workspace)}
    cleared = []
    for target in targets or []:
        folder = folders.get(target.repo)
        if folder is not None:
            set_flag(folder, target.branch, CI, "")
            cleared.append(f"{target.branch}|{target.repo}")
    return CiSettled(cleared=cleared)


@blueprint.node
def write_report(
    logger: logging.Logger,
    run_dir: str,
    workspace: str,
    lines: dict[str, str],
    order: list[str],
    gates: list[str],
) -> SettleReport:
    """Log one line per delivery and write them to the run's `settle-report.md`."""
    body = [f"{branch} {lines[branch]}" for branch in order if branch in lines]
    for line in body:
        logger.info("settle: %s", line)
    path = Path(run_dir) / "settle-report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(body) + ("\n" if body else ""), encoding="utf-8")
    return SettleReport(lines=lines, order=order, gates=gates, path=str(path))


@blueprint.node
def release_lock(logger: logging.Logger, workspace: str, run: str) -> LockResult:
    """Release the settle lock this run holds."""
    lock.release(workspace, run)
    return LockResult()


__all__ = ["ask_conflict", "clear_ci", "consume_gate", "release_lock", "sweep_deliveries", "take_lock", "write_report"]
