"""Unified stack owner for ostler: one lifecycle, lease, and validation facade across Format 1 and Format 0 stacks.

Format 0 (`ops/stack.yml`) support stays isolated inside this module via `ostler.environments`
and retires once all remaining Format 0 stacks migrate to Format 1 (`local-stack.md`).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books, config
from ostler.environments import commands, projects, runtime, spec
from ostler.environments.render import SHARED
from ostler.environments.runtime import Runner, run_command
from ostler.qa import addresses
from ostler.qa.outcome import QaOutcome
from ostler.servicebook.stack import Stack, StackError
from ostler.stack_detect import leased_copy_repos, v1_target_matches, v1_unknown_targets
from ostler.stack_v1 import (
    check_all as _v1_check_all,
    down_v1 as _v1_down,
    is_up_v1 as _v1_is_up,
    is_v1_copy as _is_v1_copy,
    ls_v1 as _v1_ls,
    render_v1 as _v1_render,
    stack_for as _v1_stack_for,
    up_v1 as _v1_up,
    v1_repo_name as _v1_repo_name,
    v1_stack_files as _v1_stack_files,
)

address = commands.cmd_address
compose_argv = commands.compose_argv
hold = runtime.hold
prune = commands.cmd_prune


def _v1_by_repo(root: Path, code: Path | None = None) -> dict[str, Path]:
    return {_v1_repo_name(root, path): path for path in _v1_stack_files(root, code)}


def _stack_file_in(folder: Path) -> Path | None:
    for name in spec.STACK_DIRS:
        candidate = folder / name / spec.STACK_FILE
        if candidate.is_file():
            return candidate
    return None


def _stack_beside_or_above(root: Path, base: Path, target: Path) -> Path | None:
    if _stack_file_in(target) is not None:
        return target
    if (base != root / spec.BOOKS_DIR or base in spec.stack_roots(root)) and _stack_file_in(base) is not None:
        return base
    return None


def service_stack_dir(root: Path, package: str, service: str) -> Path | None:
    books_root = root / spec.BOOKS_DIR
    if "/" in service:
        repo_name, _, leaf = service.partition("/")
        base = books_root / repo_name
        return _stack_beside_or_above(root, base, base / leaf)
    base = root / books.package_folder(package)
    target = base / service
    if not target.is_dir() and books_root.is_dir():
        holders = [
            child
            for child in sorted(books_root.iterdir())
            if child.is_dir() and (child / service).is_dir()
        ]
        if len(holders) == 1:
            return _stack_beside_or_above(root, holders[0], holders[0] / service)
    return _stack_beside_or_above(root, base, target)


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
    """The one stack folder covering the named services, across Format 1 and Format 0 stacks."""
    beside = list(dict.fromkeys(
        found
        for name in dict.fromkeys(services)
        if (found := service_stack_dir(root, package, name)) is not None
    ))
    if len(beside) == 1:
        return str(beside[0])
    picked = _covering_folder(root, beside) if beside else None
    return str(picked) if picked is not None else ""


def _all_stack_dirs(root: Path, code: Path | None = None) -> dict[str, tuple[Path, bool]]:
    found: dict[str, tuple[Path, bool]] = {
        spec.book_name(root, stack_file, code): (spec.book_dir(stack_file), False)
        for stack_file in spec.stack_files(root, code)
    }
    for repo, stack_file in _v1_by_repo(root, code).items():
        found[repo] = (stack_file.parent.parent, True)
    return found


def books_near(root: Path, near: Path | None = None, code: Path | None = None) -> list[str]:
    """The stack books a bring-up near *near* starts: the innermost one holding it, or every stack book."""
    found = _all_stack_dirs(root, code)
    if near is None:
        return sorted(found)
    here = near.resolve()
    inside = [name for name, (directory, _) in found.items() if here.is_relative_to(directory.resolve())]
    return [max(inside, key=lambda name: len(found[name][0].parts))] if inside else []


def story_stacks(root: Path, services: Sequence[str], package: str = spec.BOOKS_DIR, code: Path | None = None) -> list[str]:
    """The stack books covering *services*, or an empty list when none of those services declares a stack."""
    beside = list(dict.fromkeys(f for n in dict.fromkeys(services) if (f := service_stack_dir(root, package, n)) is not None))
    if not beside:
        return []
    picked = beside[0] if len(beside) == 1 else _covering_folder(root, beside)
    folders = [picked] if picked is not None else beside
    return list(dict.fromkeys(name for folder in folders for name in books_near(root, folder, code)))


def _scoped_v1_file(root: Path, v1_map: dict[str, Path], *, near: Path | None, code: Path | None, cwd: Path | None) -> Path | None:
    if near is not None:
        here = near.resolve()
        return next((p for p in v1_map.values() if here.is_relative_to(p.parent.parent.resolve())), None)
    probe = cwd or code or Path.cwd()
    if not books.namespaced(probe):
        folder = books.folder_in(root, config.repository_name(probe))
        if folder in v1_map:
            return v1_map[folder]
    else:
        leased = leased_copy_repos() or set()
        matched = [v1_map[r] for r in sorted(leased) if r in v1_map]
        if len(matched) == 1:
            return matched[0]
    if len(v1_map) == 1 and not spec.stack_files(root, code):
        return next(iter(v1_map.values()))
    return None


def _select_v1_target(
    root: Path, targets: Sequence[str], *, near: Path | None = None, code: Path | None = None, cwd: Path | None = None,
) -> tuple[Path | None, str | None]:
    v1_map = _v1_by_repo(root, code)
    if not v1_map:
        return None, None
    scoped = _scoped_v1_file(root, v1_map, near=near, code=code, cwd=cwd)
    if not targets:
        return scoped, None
    if scoped is not None:
        repo = _v1_repo_name(root, scoped)
        if all(v1_target_matches(scoped, repo, t) for t in targets):
            return scoped, None
    names = [t.split(":", 1)[0] for t in targets]
    if len(set(names)) == 1 and names[0] in v1_map:
        return v1_map[names[0]], None
    if scoped is not None and not spec.stack_files(root, code):
        return None, v1_unknown_targets(scoped, _v1_repo_name(root, scoped), targets)
    return None, None


def check(root: Path, *, runner: Runner = run_command, code: Path | None = None) -> commands.EnvOutcome:
    """Validate every Format 1 and Format 0 stack in scope under its own schema."""
    v0 = commands.cmd_check(root, runner=runner, code=code)
    v1 = _v1_check_all(root, code=code)
    all_books = sorted({*v0.data.get("books", ()), *v1["books"]})
    all_services = sorted({*v0.data.get("services", ()), *v1["services"]})
    all_errors = [*v0.data.get("errors", ()), *v1["errors"]]
    all_builds = [*v0.data.get("build_problems", ()), *v1["build_problems"]]
    data: dict[str, Any] = {
        "ok": not all_errors,
        "books": all_books,
        "services": all_services,
        "errors": all_errors,
        "build_problems": all_builds,
    }
    if all_errors:
        return commands.EnvOutcome(False, "\n".join(all_errors), data)
    return commands.EnvOutcome(True, f"{len(all_services)} services in {len(all_books)} books fit together", data)


def build_problems(root: Path, *, code: Path | None = None) -> list[str]:
    """Every stack service whose build path the code checkout lacks."""
    return list(check(root, code=code).data.get("build_problems", []))


def render(
    root: Path, targets: Sequence[str] = (), *, copy_name: str = SHARED,
    fixtures: Sequence[str] = (), cwd: Path | None = None, code: Path | None = None,
) -> commands.EnvOutcome:
    v1_file, v1_error = _select_v1_target(root, targets, code=code, cwd=cwd)
    if v1_error:
        return commands.EnvOutcome(False, v1_error, {"ok": False, "copy": copy_name})
    if v1_file is not None:
        return _v1_render(root, v1_file, copy_name=copy_name, code=code, cwd=cwd)
    return commands.cmd_render(root, targets, copy_name=copy_name, fixtures=fixtures, cwd=cwd, code=code)


def up(
    root: Path, targets: Sequence[str] = (), *, copy_name: str = SHARED,
    fixtures: Sequence[str] = (), fresh: bool = False, wait_seconds: int = commands.DEFAULT_WAIT_SECONDS,
    holder: int | None = None, near: Path | None = None, runner: Runner = run_command,
    code: Path | None = None, cwd: Path | None = None,
) -> commands.EnvOutcome:
    """Bring up a Format 1 or Format 0 stack under *copy_name*."""
    v1_file, v1_error = _select_v1_target(root, targets, near=near, code=code, cwd=cwd)
    if v1_error:
        return commands.EnvOutcome(False, v1_error, {"ok": False, "copy": copy_name})
    if v1_file is not None:
        copy = runtime.copy_for(root, copy_name, code)
        commands.reclaim(keep=copy, runner=runner)
        if holder is None and os.environ.get(addresses.LEASE_ENV, "") == copy.name:
            holder = runtime.holder_from_env()
        return _v1_up(root, v1_file, copy_name=copy_name, fresh=fresh, wait_seconds=wait_seconds, holder=holder, code=code, cwd=cwd)
    work_cwd = cwd or (code if code is not None and not books.namespaced(code) else None)
    return commands.cmd_up(
        root, targets, copy_name=copy_name, fixtures=fixtures, fresh=fresh,
        wait_seconds=wait_seconds, holder=holder, cwd=work_cwd, runner=runner, code=code,
    )


def down(
    root: Path,
    *,
    copy_name: str = SHARED,
    keep_data: bool = False,
    runner: Runner = run_command,
    code: Path | None = None,
) -> commands.EnvOutcome:
    """Tear down a Format 1 or Format 0 copy."""
    copy = runtime.copy_for(root, copy_name, code)
    if _is_v1_copy(copy):
        return _v1_down(copy, keep_data=keep_data)
    return commands.cmd_down(root, copy_name=copy_name, keep_data=keep_data, runner=runner, code=code)


def reset(
    root: Path,
    copy_name: str,
    wait_seconds: int = commands.DEFAULT_WAIT_SECONDS,
    *,
    runner: Runner = run_command,
    code: Path | None = None,
) -> int:
    copy = runtime.copy_for(root, copy_name, code)
    manifest = runtime.read_manifest(copy.directory)
    if manifest.get("format") == 1 and isinstance(manifest.get("stack_file"), str):
        outcome = _v1_up(root, Path(str(manifest["stack_file"])), copy_name=copy_name, fresh=True, wait_seconds=wait_seconds, code=code)
        print(outcome.message)
        return 0 if outcome.ok else 1
    return commands.cmd_reset(root, copy_name, wait_seconds, runner=runner, code=code)


def ls(
    root: Path,
    *,
    all_copies: bool = False,
    runner: Runner = run_command,
    code: Path | None = None,
) -> commands.EnvOutcome:
    if all_copies:
        return commands.cmd_ls_all(runner=runner)
    v0 = commands.cmd_ls(root, runner=runner, code=code)
    by_ref: dict[str, list[str]] = {}
    for row in v0.data.get("copies", ()):
        for ref in row.get("targets", ()):
            by_ref.setdefault(ref, []).append(str(row["copy"]))
    v1_rows, v1_lines = _v1_ls(root, code=code, by_ref=by_ref)
    if not v1_rows:
        return v0
    v0_services = list(v0.data.get("services", ()))
    services = [*v0_services, *v1_rows]
    if v0_services:
        message = "\n".join([v0.message, "", *v1_lines])
    else:
        copy_lines = [
            f"{row['copy']}  {row['status']}  {', '.join(row.get('targets', ()))}"
            for row in v0.data.get("copies", ())
        ]
        message = "\n".join([*v1_lines, *([""] + copy_lines if copy_lines else [])])
    return commands.EnvOutcome(v0.ok, message, {**v0.data, "services": services})


def is_up(root: Path, copy_name: str = SHARED, *, runner: Runner = run_command, code: Path | None = None) -> bool:
    """Whether *copy_name* currently has running containers on this machine."""
    copy = runtime.copy_for(root, copy_name, code)
    if not copy.directory.is_dir():
        return False
    return _v1_is_up(copy) if _is_v1_copy(copy) else projects.project_states(runner).running(copy.project)


def run_env(
    root: Path, lease: str = "", near: Path | None = None, holder: int | None = None,
    code: Path | None = None, targets: Sequence[str] | None = None,
) -> dict[str, str] | None:
    """Environment variables a command run against the leased copy reads."""
    resolved = list(targets) if targets is not None else books_near(root, near, code)
    if not resolved:
        return None
    copy = runtime.copy_for(root, lease or SHARED, code)
    env = {addresses.LEASE_ENV: lease or SHARED}
    if lease and holder:
        env[runtime.HOLDER_ENV] = str(holder)
    env[runtime.COPY_DIR_ENV] = str(copy.directory)
    env[addresses.BOOK_ENV] = str(copy.directory / runtime.ADDRESSES)
    return env


def lease_up(
    root: Path, *, lease: str = "", near: Path | None = None, holder: int | None = None,
    runner: Runner = run_command, code: Path | None = None, targets: Sequence[str] | None = None,
) -> QaOutcome | None:
    """Bring the stack near *near* (or explicit *targets*) up under *lease*, or None when none covers it."""
    chosen = list(targets) if targets is not None else books_near(root, near, code)
    if not chosen:
        return None
    outcome = up(root, chosen, copy_name=lease or SHARED, holder=holder, near=near, runner=runner, code=code)
    data = {**outcome.data, "lease": lease, "ready": "yes" if outcome.ok else "no"}
    if not outcome.ok:
        return QaOutcome(False, f"stack bring-up failed: {outcome.message}", data)
    where = data.get("entry_url") or "(no entry url)"
    return QaOutcome(True, f"stack brought up and healthy at {where}", data)


def lease_down(
    root: Path, *, lease: str = "", near: Path | None = None,
    runner: Runner = run_command, code: Path | None = None, targets: Sequence[str] | None = None,
) -> QaOutcome | None:
    """Tear down the copy *lease* holds, returning None when no stack covers *near* or *targets*."""
    chosen = list(targets) if targets is not None else books_near(root, near, code)
    if not chosen:
        return None
    outcome = down(root, copy_name=lease or SHARED, runner=runner, code=code)
    data = {**outcome.data, "lease": lease, "torn_down": "yes" if outcome.ok else "no"}
    return QaOutcome(outcome.ok, "stack torn down" if outcome.ok else outcome.message, data)


def open_v1_stack(root: Path, repository: str, *, copy_name: str = SHARED, code: Path | None = None) -> Stack:
    """Open a Format 1 `Stack` bound to the unified leased copy directory."""
    file = root / "services" / repository / "stack" / "stack.yml"
    if not file.is_file():
        file = root / "services" / "stack" / "stack.yml"
    if not file.is_file():
        raise StackError(f"the books of {repository} have no stack: {root / 'services' / repository / 'stack' / 'stack.yml'} does not exist")
    return _v1_stack_for(root, file, copy_name=copy_name, code=code)


__all__ = [
    "address",
    "books_near",
    "build_problems",
    "check",
    "compose_argv",
    "down",
    "hold",
    "is_up",
    "lease_down",
    "lease_up",
    "ls",
    "open_v1_stack",
    "prune",
    "render",
    "reset",
    "run_env",
    "service_stack_dir",
    "story_near",
    "story_stacks",
    "up",
]
