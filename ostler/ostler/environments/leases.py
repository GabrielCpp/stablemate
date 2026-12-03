"""A QA run's copy of the stack: the books near what it tests, up under the run's lease.

A book's `stack.yml` is brought up as a copy, and each function here answers None for a place no
`stack.yml` covers.
"""

from __future__ import annotations

from pathlib import Path

from ostler.environments import commands, runtime, spec
from ostler.environments.render import SHARED
from ostler.environments.runtime import Runner, run_command
from ostler.qa import addresses
from ostler.qa.outcome import QaOutcome


def books_near(root: Path, near: Path | None = None, code: Path | None = None) -> list[str]:
    """The books a bring-up near *near* starts: the innermost one holding it, or every book."""
    found = {spec.book_name(root, stack_file, code): spec.book_dir(stack_file)
             for stack_file in spec.stack_files(root, code)}
    if near is None:
        return sorted(found)
    here = near.resolve()
    inside = [name for name, directory in found.items() if here.is_relative_to(directory.resolve())]
    return [max(inside, key=lambda name: len(found[name].parts))] if inside else []


def run_env(root: Path, lease: str = "", near: Path | None = None,
            holder: int | None = None, code: Path | None = None) -> dict[str, str] | None:
    """The copy's name, its holder and the address book a command run against the copy finds in its environment, the shared copy's without a lease."""
    if not books_near(root, near, code):
        return None
    copy = runtime.copy_for(root, lease or SHARED, code)
    env = {addresses.LEASE_ENV: lease or SHARED}
    if lease and holder:
        env[runtime.HOLDER_ENV] = str(holder)
    env[runtime.COPY_DIR_ENV] = str(copy.directory)
    env[addresses.BOOK_ENV] = str(copy.directory / runtime.ADDRESSES)
    return env


def up(root: Path, *, lease: str = "", near: Path | None = None, holder: int | None = None,
       runner: Runner = run_command, code: Path | None = None) -> QaOutcome | None:
    """Bring the books near *near* up as the copy *lease* names, held by the process *holder*."""
    books = books_near(root, near, code)
    if not books:
        return None
    outcome = commands.cmd_up(root, books, copy_name=lease or SHARED, holder=holder,
                              runner=runner, code=code)
    data = {**outcome.data, "lease": lease, "ready": "yes" if outcome.ok else "no"}
    if not outcome.ok:
        return QaOutcome(False, f"stack bring-up failed: {outcome.message}", data)
    where = data.get("entry_url") or "(no entry url)"
    return QaOutcome(True, f"stack brought up and healthy at {where}", data)


def down(root: Path, *, lease: str = "", near: Path | None = None,
         runner: Runner = run_command, code: Path | None = None) -> QaOutcome | None:
    """Tear down the copy *lease* names, or the shared copy without one."""
    if not books_near(root, near, code):
        return None
    outcome = commands.cmd_down(root, copy_name=lease or SHARED, runner=runner, code=code)
    data = {**outcome.data, "lease": lease, "torn_down": "yes" if outcome.ok else "no"}
    return QaOutcome(outcome.ok, "stack torn down" if outcome.ok else outcome.message, data)


__all__ = ["books_near", "down", "run_env", "up"]
