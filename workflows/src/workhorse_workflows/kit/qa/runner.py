"""Bring a book's stack up and tear it down through ostler — family-neutral."""
from __future__ import annotations

import logging
import os
import re
from collections.abc import Sequence
from pathlib import Path

from ostler.environments import commands, leases, runtime, spec
from ostler.qa import devices, stack
from ostler.qa.outcome import QaOutcome, StepFailure
from workhorse._vendor.stablemate_core import books

from workhorse_workflows.kit.qa.schemas import StackStatus
from workhorse_workflows.kit import find_book_root, find_repo_root

def _stack_beside_or_above(base: Path, target: Path, books_root: Path) -> Path | None:
    if (target / spec.OPS_DIR / spec.STACK_FILE).is_file():
        return target
    if base != books_root and (base / spec.OPS_DIR / spec.STACK_FILE).is_file():
        return base
    return None


def _service_stack_dir(root: Path, package: str, service: str) -> Path | None:
    books_root = root / spec.BOOKS_DIR
    if "/" in service:
        repo_name, _, leaf = service.partition("/")
        base = books_root / repo_name
        return _stack_beside_or_above(base, base / leaf, books_root)
    base = root / books.package_folder(package)
    target = base / service
    if not target.is_dir() and books_root.is_dir():
        holders = [
            child
            for child in sorted(books_root.iterdir())
            if child.is_dir() and (child / service).is_dir()
        ]
        if len(holders) == 1:
            return _stack_beside_or_above(holders[0], holders[0] / service, books_root)
    return _stack_beside_or_above(base, target, books_root)


def _covering_folder(root: Path, folders: Sequence[Path]) -> Path | None:
    catalog = spec.load(root)
    by_directory = {book.directory: book for book in catalog.books.values()}

    def covers(folder: Path, other: Path) -> bool:
        if folder == other:
            return True
        book = by_directory.get(folder)
        if book is None:
            return False
        reached = (catalog.books.get(name) for name in book.reaches if ":" not in name)
        return any(target is not None and other.is_relative_to(target.directory) for target in reached)

    covering = [folder for folder in folders if all(covers(folder, other) for other in folders)]
    return covering[0] if len(covering) == 1 else None


def story_near(root: Path, services: Sequence[str] = (), package: str = spec.BOOKS_DIR) -> str:
    """The one stack book folder covering the named services, else nothing."""
    beside = list(dict.fromkeys(
        found
        for name in dict.fromkeys(services)
        if (found := _service_stack_dir(root, package, name)) is not None
    ))
    if len(beside) == 1:
        return str(beside[0])
    picked = _covering_folder(root, beside) if beside else None
    return str(picked) if picked is not None else ""


def stack_build_problems(repo_dir: str = "") -> list[str]:
    """Each service of the books' stacks that builds from a path the code checkout lacks, by `ostler env check`."""
    outcome = commands.cmd_check(find_book_root(repo_dir), code=find_repo_root(repo_dir))
    return list(outcome.data.get("build_problems", []))


def copy_lease(*parts: str) -> str:
    """The lease a run names its stack copy with: *parts* joined, lowercased, and reduced to what a container name takes."""
    joined = "-".join(part for part in parts if part).lower()
    return re.sub(r"[^a-z0-9_-]+", "-", joined).lstrip("-_")


def stack_env(root: Path, near: str = "", lease: str = "", repo_dir: str = "") -> dict[str, str]:
    """What a command run against the stack *near* selects finds in its environment: the lease and its book."""
    code = find_repo_root(repo_dir)
    return leases.run_env(root, lease, Path(near) if near else None, holder=os.getpid(),
                          code=code) or {}


def release_copy(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
) -> QaOutcome | None:
    """Tear down the copy *lease* holds of a per-run stack, or None when the stack is shared and stays serving."""
    root = find_book_root(repo_dir)
    near_path = Path(near) if near else None
    code = find_repo_root(repo_dir)
    if not lease or not leases.books_near(root, near_path, code):
        return None
    return leases.down(root, lease=lease, near=near_path, code=code)


def hold_copy(repo_dir: str = "", lease: str = "") -> bool:
    """Name this process as the holder of the run's copy, so a resumed run keeps what it leased."""
    if not lease:
        return False
    return runtime.hold(find_book_root(repo_dir), lease, os.getpid(), find_repo_root(repo_dir))


def ensure_stack(
    logger: logging.Logger,
    repo_dir: str = "",
    near: str = "",
    lease: str = "",
) -> StackStatus:
    """Bring the durable QA stack up (or adopt one already serving) before the runner."""
    root = find_book_root(repo_dir)
    near_path = Path(near) if near else None
    code = find_repo_root(repo_dir)
    copied = leases.up(root, lease=lease, near=near_path, holder=os.getpid(), code=code)
    if copied is None:
        return StackStatus(
            ready="unneeded",
            notes=("No service book declares `ops/stack.yml` near this story, so there is no "
                   "stack to bring up."),
        )
    if not copied.ok:
        return _copy_status(copied)
    booted = devices.bring_up_book_devices(
        root, near=near_path, code=code,
        env=leases.run_env(root, lease, near_path, holder=os.getpid(), code=code), logger=logger)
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


__all__ = ["copy_lease", "ensure_stack", "hold_copy", "release_copy", "stack_env", "stack_stopped", "story_near"]
