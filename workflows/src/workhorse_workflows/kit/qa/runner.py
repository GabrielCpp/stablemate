"""Bring a book's stack up and tear it down through ostler — family-neutral."""
from __future__ import annotations

import logging
import os
import re
from collections.abc import Sequence
from pathlib import Path

from ostler import stack as ostler_stack
from ostler.qa import devices, stack
from ostler.qa.outcome import QaOutcome, StepFailure
from ostler.stack_v1 import v1_stack_files

from workhorse_workflows.kit.qa.schemas import StackStatus
from workhorse_workflows.kit import find_book_package, find_book_root, find_repo_root

_service_stack_dir = ostler_stack.service_stack_dir
story_near = ostler_stack.story_near
story_stacks = ostler_stack.story_stacks


def stack_folders(repo_dir: str, services: Sequence[str]) -> dict[str, list[str]]:
    """The stack folders *services* need, each with the services its stack runs, read from where their books sit. One that no folder names is under the empty path."""
    root, package = find_book_root(repo_dir), find_book_package(repo_dir)
    if near := story_near(root, services, package):
        return {near: list(services)}
    separate = {path.parent.parent for path in v1_stack_files(root, find_repo_root(repo_dir))}
    folders: dict[str, list[str]] = {}
    stackless: list[str] = []
    for name in services:
        folder = _service_stack_dir(root, package, name)
        if folder is None:
            stackless.append(name)
        else:
            folders.setdefault(str(folder) if folder in separate else "", []).append(name)
    if not folders:
        return {"": stackless}
    folders[next(iter(folders))] += stackless
    return folders


def stack_build_problems(repo_dir: str = "") -> list[str]:
    """Each service of the books' stacks that builds from a path the code checkout lacks, by `ostler env check`."""
    return ostler_stack.build_problems(find_book_root(repo_dir), code=find_repo_root(repo_dir))


def copy_lease(*parts: str) -> str:
    """The lease a run names its stack copy with: *parts* joined, lowercased, and reduced to what a container name takes."""
    joined = "-".join(part for part in parts if part).lower()
    return re.sub(r"[^a-z0-9_-]+", "-", joined).lstrip("-_")


def _targets_for(root: Path, repo_dir: str, services: Sequence[str] | None, code: Path) -> list[str] | None:
    if services is None:
        return None
    return ostler_stack.story_stacks(root, services, find_book_package(repo_dir), code)


def stack_env(
    root: Path, near: str = "", lease: str = "", repo_dir: str = "", services: Sequence[str] | None = None
) -> dict[str, str]:
    """What a command run against the stack *near* selects finds in its environment: the lease and its book."""
    code = find_repo_root(repo_dir)
    targets = _targets_for(root, repo_dir, services, code)
    return ostler_stack.run_env(root, lease, Path(near) if near else None, holder=os.getpid(),
                                code=code, targets=targets) or {}


def release_copy(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
    services: Sequence[str] | None = None,
) -> QaOutcome | None:
    """Tear down the copy *lease* holds of a per-run stack, or None when the stack is shared and stays serving."""
    root = find_book_root(repo_dir)
    near_path = Path(near) if near else None
    code = find_repo_root(repo_dir)
    targets = _targets_for(root, repo_dir, services, code)
    needed = targets if targets is not None else ostler_stack.books_near(root, near_path, code)
    if not lease or not needed:
        return None
    return ostler_stack.lease_down(root, lease=lease, near=near_path, code=code, targets=targets)


def hold_copy(repo_dir: str = "", lease: str = "") -> bool:
    """Name this process as the holder of the run's copy, and confirm its containers are still serving."""
    if not lease:
        return False
    root, code = find_book_root(repo_dir), find_repo_root(repo_dir)
    return ostler_stack.hold(root, lease, os.getpid(), code) and ostler_stack.is_up(root, lease, code=code)


def ensure_stack(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
    services: Sequence[str] | None = None,
) -> StackStatus:
    """Bring the durable QA stack up (or adopt one already serving) before the runner."""
    root = find_book_root(repo_dir)
    near_path = Path(near) if near else None
    code = find_repo_root(repo_dir)
    targets = _targets_for(root, repo_dir, services, code)
    copied = ostler_stack.lease_up(
        root, lease=lease, near=near_path, holder=os.getpid(), code=code, targets=targets
    )
    if copied is None:
        return StackStatus(
            ready="unneeded",
            notes=("No service book declares `stack/stack.yml` near this story, so there is no "
                   "stack to bring up."),
        )
    if not copied.ok:
        return _copy_status(copied)
    booted = devices.bring_up_book_devices(
        root, near=near_path, code=code,
        env=ostler_stack.run_env(root, lease, near_path, holder=os.getpid(), code=code, targets=targets), logger=logger)
    if booted and booted[-1].get("ready") != "yes":
        last = booted[-1]
        return StackStatus(
            ready="no", failed_step=last.get("failed_step", ""),
            notes=device_failure(
                _device_failure(last.get("failed_step", "unknown"), (last.get("error") or "").strip(), lease),
                (last.get("manifest") or {}).get("stack_file") or last.get("source", "")))
    status = _copy_status(copied)
    phones = [result["said"] for result in booted if result.get("said")]
    if phones:
        status = status.model_copy(update={"notes": f"{status.notes} Plays drive the {', '.join(phones)}."})
    return status


def _copy_status(outcome: QaOutcome) -> StackStatus:
    if outcome.ok:
        return StackStatus(ready="yes", entry_url=str(outcome.data.get("entry_url", "")),
                           notes=f"Stack {outcome.message.removeprefix('stack ')}.")
    return StackStatus(ready="no", failed_step="stack.yml", notes=outcome.message)


def release_stack(logger: logging.Logger, owned_pgids: tuple[str, ...]) -> None:
    """Stop the process groups a bring-up started, newest first, and leave an adopted one up.

    It never raises, because ostler's teardown fails soft on a process group, so a caller releases
    in a `finally` and a failure of the work it wraps is never masked.
    """
    for pgid in reversed(owned_pgids):
        _ = stack.teardown_app(pgid, "", "", logger=logger)


def _group_running(pgid: int) -> bool:
    """Whether a process other than a zombie is left in the process group *pgid*."""
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text(encoding="ascii", errors="replace").rpartition(")")[2].split()
        except OSError:
            continue
        if len(fields) > 2 and fields[2] == str(pgid) and fields[0] != "Z":
            return True
    return False


def stack_stopped(owned_pgids: tuple[str, ...]) -> str:
    """Why the app stopped serving: a process group bring-up launched and left serving has no process left, or nothing when each still runs.

    Bring-up owns a group only when its launch command was still running once the app answered,
    and only when the group still runs once every stack is up, since a later stack's bring-up
    reaps a server an earlier one left on the same port. A group that empties afterwards is a
    server that exited, never a bring-up that handed off.
    """
    for pgid in owned_pgids:
        if pgid.isdigit() and not _group_running(int(pgid)):
            return (f"the server the stack's bring-up launched (process group {pgid}) exited during the run, "
                    "so the app stopped serving and no later scenario could reach it; the step that "
                    "launches it must start a server that keeps serving until the run stops it, with no "
                    "time limit of its own")
    return ""


def _device_failure(step: str, error: str, lease: str) -> StepFailure:
    """The failure of a phone or device step of the copy *lease*, with the tail of the step's stderr in *error*."""
    if step.startswith("phone "):
        return StepFailure("phone", step.removeprefix("phone "), error, lease)
    return StepFailure("device step", step, error, lease)


def device_failure(failure: StepFailure, stack_file: str) -> str:
    """Why a phone or device step failed on its copy, and the book's stack file whose block repairs it."""
    if failure.kind == "phone":
        return f"The {failure.text()}. Attach a phone, or repair `phone:` in `{stack_file}`."
    return f"Device step `{failure.name}` failed on copy {failure.copy}" + (
        f":\n{failure.stderr_tail}" if failure.stderr_tail else "") + f"\nRepair that step under `device:` in `{stack_file}`."


__all__ = ["copy_lease", "ensure_stack", "hold_copy", "release_copy", "stack_env", "stack_folders", "stack_stopped", "story_near", "story_stacks"]
