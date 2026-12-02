"""The `ostler env` commands: render, bring up, list, read and tear down a copy of the stack."""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn

from ostler.environments import render as render_mod
from ostler.environments import runtime, secrets
from ostler.environments import spec
from ostler.environments.render import SHARED, Copy, RenderError
from ostler.environments.runtime import Compose, Runner, run_command
from ostler.qa import addresses

DEFAULT_WAIT_SECONDS = 900
OUTPUTS_ENV = "outputs.env"
ABOUT_WIDTH = 45


@dataclass
class EnvOutcome:
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Prepared:
    catalog: spec.Catalog
    services: list[spec.Service]
    copy: Copy
    fixtures: list[str]
    pinned: dict[str, int] = field(default_factory=dict)


def _fail(message: str, **data: Any) -> EnvOutcome:
    return EnvOutcome(False, message, {"ok": False, "error": message, **data})


def _default_targets(catalog: spec.Catalog, cwd: Path) -> list[str]:
    here = cwd.resolve()
    inside = [book for book in catalog.books.values()
              if here.is_relative_to(book.directory.resolve())]
    if inside:
        return [max(inside, key=lambda book: len(book.directory.parts)).name]
    return sorted(catalog.books)


def prepare(
    root: Path, targets: Sequence[str], *, copy_name: str, fixtures: Sequence[str],
    cwd: Path | None = None, code: Path | None = None,
) -> Prepared | EnvOutcome:
    """The services, copy and fixture sets one bring-up of *targets* works with."""
    problem = addresses.lease_problem(copy_name)
    if problem:
        return _fail(f"`{copy_name}` cannot name a copy: {problem}")
    catalog = spec.load(root, code)
    if catalog.errors:
        return _fail("the stack files do not fit together:\n- " + "\n- ".join(catalog.errors),
                     errors=catalog.errors)
    if not catalog.books:
        return _fail(f"no book under {root} has an {spec.OPS_DIR}/{spec.STACK_FILE}")
    chosen = list(targets) or _default_targets(catalog, cwd or Path.cwd())
    copy = runtime.copy_for(root, copy_name, code)
    previous = runtime.read_manifest(copy.directory)
    try:
        resolved = {target: spec.resolve_target(catalog, target) for target in chosen}
        named = {catalog.services[ref].book
                 for target, refs in resolved.items() if ":" not in target for ref in refs}
        kept = [ref for ref in _listed(previous, "targets")
                if ref in catalog.services and catalog.services[ref].book not in named]
        services = spec.closure(catalog, [*kept, *chosen])
        carried = [service for service in services if service.ref in kept]
        sets = _fixture_sets(catalog, services, carried, fixtures, _listed(previous, "fixtures"))
    except (KeyError, RenderError) as exc:
        return _fail(str(exc.args[0]) if exc.args else str(exc))
    return Prepared(catalog, services, copy, sets)


def _listed(manifest: dict[str, object], key: str) -> list[str]:
    listed = manifest.get(key)
    return [str(item) for item in listed] if isinstance(listed, list) else []


def _fixture_sets(
    catalog: spec.Catalog, services: list[spec.Service], carried: list[spec.Service],
    chosen: Sequence[str], loaded: Sequence[str],
) -> list[str]:
    if chosen or not carried:
        return render_mod.fixture_sets(catalog, services, chosen)
    held = {name for service in carried for name in service.fixtures}
    retained = [name for name in loaded if name in held]
    fresh = [service for service in services if service not in carried]
    added = [name for name in render_mod.fixture_sets(catalog, fresh, ())
             if name not in held]
    return list(dict.fromkeys([*retained, *added]))


def cmd_check(root: Path, *, runner: Runner = run_command, code: Path | None = None) -> EnvOutcome:
    """Every reason the books' stack files do not fit together, and every `${NAME}` no source defines."""
    catalog = spec.load(root, code)
    builds: list[str] = []
    if not catalog.errors and catalog.books:
        names, builds = _check_problems(root, catalog, runner, code)
        catalog.errors += [*names, *builds]
    data = {"ok": not catalog.errors, "books": sorted(catalog.books),
            "services": sorted(catalog.services), "errors": catalog.errors,
            "build_problems": builds}
    if catalog.errors:
        return EnvOutcome(False, "\n".join(catalog.errors), data)
    return EnvOutcome(True, f"{len(catalog.services)} services in {len(catalog.books)} books fit "
                            "together", data)


def cmd_render(
    root: Path, targets: Sequence[str] = (), *, copy_name: str = SHARED,
    fixtures: Sequence[str] = (), cwd: Path | None = None, code: Path | None = None,
) -> EnvOutcome:
    """Write the copy's compose file and helper files without starting anything."""
    prepared = prepare(root, targets, copy_name=copy_name, fixtures=fixtures, cwd=cwd, code=code)
    if isinstance(prepared, EnvOutcome):
        return prepared
    try:
        written = _write(root, prepared, _rendered(root, prepared, code), started=False)
    except RenderError as exc:
        return _fail(str(exc))
    return EnvOutcome(True, f"rendered {prepared.copy.name} into {prepared.copy.directory}",
                      _summary(prepared, files=[str(path) for path in written]))


def cmd_up(
    root: Path, targets: Sequence[str] = (), *, copy_name: str = SHARED,
    fixtures: Sequence[str] = (), fresh: bool = False, cwd: Path | None = None,
    wait_seconds: int = DEFAULT_WAIT_SECONDS, holder: int | None = None,
    runner: Runner = run_command, code: Path | None = None,
) -> EnvOutcome:
    """Bring *targets* and everything they need up as the copy *copy_name*, then read its addresses."""
    prepared = prepare(root, targets, copy_name=copy_name, fixtures=fixtures, cwd=cwd, code=code)
    if isinstance(prepared, EnvOutcome):
        return prepared
    copy = prepared.copy
    reclaimed, pruned = _reclaim(keep=copy, runner=runner)
    if copy.shared:
        taken = _taken_ports(prepared, targets, runner)
        if taken:
            return _fail(taken, copy=copy.name)
    if holder is None and os.environ.get(addresses.LEASE_ENV, "") == copy.name:
        holder = runtime.holder_from_env()
    return _bring_up(root, prepared, fresh=fresh, cwd=cwd, wait_seconds=wait_seconds,
                     holder=holder, runner=runner, reclaimed=reclaimed, pruned=pruned, code=code)


def _bring_up(
    root: Path, prepared: Prepared, *, fresh: bool, cwd: Path | None, wait_seconds: int,
    holder: int | None, runner: Runner, reclaimed: list[str] | None = None,
    pruned: list[dict[str, str]] | None = None, keep: dict[str, object] | None = None,
    code: Path | None = None,
) -> EnvOutcome:
    """Render, start and read the addresses of *prepared*; *keep* is a manifest whose holder, starter and worktree are kept."""
    copy = prepared.copy
    compose = Compose(copy, runner)
    began = time.monotonic()
    if fresh and (copy.directory / render_mod.COMPOSE_FILE).is_file():
        compose.down(keep_data=False)
    source = secrets.source_for(prepared.catalog, root, runner)
    try:
        rendered = _rendered(root, prepared, code)
        problems = secrets.missing_names(rendered, prepared.catalog, prepared.services, source)
        if problems:
            return _fail(_missing_message(problems), copy=copy.name)
        env_files = source.files(copy)
    except RenderError as exc:
        return _fail(str(exc), copy=copy.name)
    except secrets.SecretError as exc:
        return _fail(str(exc), copy=copy.name)
    running = runtime.project_states(runner).running(copy.project)
    started_by: dict[str, object] | None = None
    if keep is not None:
        started_by = _record(keep, "started_by")
    elif not running:
        started_by = runtime.holder_stamp(holder) if holder else {}
    elif holder:
        recorded = runtime.read_manifest(copy.directory).get("started_by")
        if recorded and not runtime.holder_alive(recorded):
            started_by = runtime.holder_stamp(holder)
    jobs = [service for service in prepared.services if service.outputs]
    produced = copy.directory / runtime.SECRETS_DIR / OUTPUTS_ENV
    _write(root, prepared, rendered, started=True, holder=holder,
           env_files=[*env_files, produced] if jobs else env_files,
           exec_prefix=source.exec_prefix(), started_by=started_by,
           worktree="" if keep is not None else runtime.worktree_of(cwd or Path.cwd()),
           holder_record=_record(keep, "holder") if keep is not None
           else runtime.holder_stamp(holder or os.getpid()) if not copy.shared else None)
    runtime.touch_used(copy.directory)
    if jobs:
        problem = _run_jobs(prepared, jobs, produced, compose, wait_seconds)
        if problem:
            return _fail(problem, copy=copy.name)
    pins = bool(prepared.pinned)
    outcome = compose.up(wait_seconds=wait_seconds, capture=pins, once=[s.compose_name for s in prepared.services if s.once])
    _drop_raw_outputs(copy, jobs)
    if pins:
        for text in (outcome.stdout, outcome.stderr):
            if text:
                print(text, end="" if text.endswith("\n") else "\n", file=sys.stderr)
    if outcome.returncode != 0:
        return _fail(f"docker compose could not bring {copy.name} up (exit {outcome.returncode}); "
                     f"read `ostler env compose --copy {copy.name} -- logs`"
                     + (_pinned_sentence(prepared.pinned, f"{outcome.stdout}\n{outcome.stderr}")
                        if pins else ""), copy=copy.name)
    book: dict[str, str] = {}
    hosts: dict[str, str] = {}
    probes: dict[str, tuple[str, int]] = {}
    for service in prepared.services:
        if not service.address:
            continue
        published = compose.port(service.compose_name, service.port)
        if not published:
            return _fail(f"{service.ref} is up but compose reports no host port for "
                         f"{service.port}", copy=copy.name)
        book[service.address] = runtime.host_url(service.scheme, published, service.host)
        number = published.rpartition(":")[2]
        hosts[addresses.hosts_key(service.compose_name, service.port)] = f"localhost:{number}"
        if number.isdigit():
            probes[service.ref] = ("localhost", int(number))
    refusing = runtime.await_ports(probes, began + wait_seconds)
    if refusing:
        host, port = probes[refusing]
        return _fail(f"{refusing} did not accept a connection on {host}:{port} within "
                     f"{wait_seconds}s", copy=copy.name)
    book_file = copy.directory / runtime.ADDRESSES
    addresses.write_books({book_file: book, copy.directory / runtime.HOSTS: hosts})
    entry = next((book[service.address] for service in reversed(prepared.services)
                  if service.address), "")
    lines = [f"{name}: {url}" for name, url in sorted(book.items())]
    lines += [f"reclaimed {name}, whose run is gone" for name in reclaimed or []]
    lines += [_prune_line(row) for row in pruned or []]
    return EnvOutcome(True, "\n".join([f"{copy.name} is up", *lines]),
                      _summary(prepared, addresses=book, address_book=str(book_file),
                               entry_url=entry, reclaimed=reclaimed or [], pruned=pruned or []))


def _pinned_sentence(pinned: Mapping[str, int], output: str) -> str:
    """The sentence that tells a failed reset start that it pins the copy's ports, naming the one compose refused when its *output* shows it."""
    sentence = " A reset pins the copy's host ports to the ones it had and never takes a new one."
    refused = [port for port in dict.fromkeys(pinned.values())
               if re.search(rf":{port}\b", output)
               and re.search(r"already allocated|already in use|Bind for|address in use", output)]
    if refused:
        sentence = (f" A reset pins the copy's host ports to the ones it had, and host port "
                    f"{refused[0]} was refused.")
    return sentence


def _pins(book: Mapping[str, str], services: Sequence[spec.Service]) -> dict[str, int]:
    """The host port each of *services* was published on in the address *book*."""
    pinned: dict[str, int] = {}
    for service in services:
        number = book.get(service.address, "").rpartition(":")[2] if service.address else ""
        if number.isdigit():
            pinned[service.ref] = int(number)
    return pinned


def _record(manifest: dict[str, object], key: str) -> dict[str, object]:
    value = manifest.get(key)
    return {str(name): item for name, item in value.items()} if isinstance(value, dict) else {}


def _holder_pid(manifest: dict[str, object]) -> int | None:
    """The pid of the live process a manifest records as the copy's holder, or None when nothing holds it."""
    holder = manifest.get("holder")
    pid = holder.get("pid") if isinstance(holder, dict) else None
    if isinstance(pid, int) and pid > 0 and runtime.holder_alive(holder):
        return pid
    return None


def reset(root: Path, copy_name: str, wait_seconds: int = DEFAULT_WAIT_SECONDS, *,
          runner: Runner = run_command, code: Path | None = None) -> tuple[int, float, str]:
    """Bring the copy back up on its recorded targets and fixture sets with its data dropped; the exit code, the seconds it took and the tail of the output."""
    began = time.monotonic()
    outcome = _reset(root, copy_name, wait_seconds, runner, code)
    tail = "\n".join(outcome.message.splitlines()[-20:])
    return (0 if outcome.ok else 1), time.monotonic() - began, tail


def _reset(root: Path, copy_name: str, wait_seconds: int, runner: Runner,
           code: Path | None = None) -> EnvOutcome:
    copy = runtime.copy_for(root, copy_name, code)
    manifest = runtime.read_manifest(copy.directory)
    if not manifest.get("started"):
        return _fail(f"no copy named {copy_name} is up: bring it up with ostler env up")
    pid = _holder_pid(manifest)
    if pid is not None and pid != runtime.holder_from_env():
        return _fail(f"{copy_name} is in use by pid {pid}: a reset would pull its data from "
                     "under a play", copy=copy_name)
    prepared = prepare(root, _listed(manifest, "targets"), copy_name=copy_name,
                       fixtures=_listed(manifest, "fixtures"), code=code)
    if isinstance(prepared, EnvOutcome):
        return prepared
    if not copy.shared:
        prepared.pinned.update(_pins(read_book(copy), prepared.services))
    return _bring_up(root, prepared, fresh=True, cwd=None, wait_seconds=wait_seconds,
                     holder=None, runner=runner, keep=manifest, code=code)


def cmd_reset(root: Path, copy_name: str, wait_seconds: int = DEFAULT_WAIT_SECONDS, *,
              runner: Runner = run_command, code: Path | None = None) -> int:
    """Reset the copy and print `reset NAME in Ns`, or what went wrong."""
    status, took, shown = reset(root, copy_name, wait_seconds, runner=runner, code=code)
    print(f"reset {copy_name} in {took:.0f}s" if status == 0 else shown,
          file=sys.stdout if status == 0 else sys.stderr)
    return status


def _taken_ports(prepared: Prepared, targets: Sequence[str], runner: Runner) -> str:
    """Why the shared copy cannot publish its fixed host ports, or empty when every one is free."""
    fixed = [service for service in prepared.services if service.address and service.host_port]
    if not fixed:
        return ""
    occupants = runtime.port_occupants(runner)
    owners = {copy.project: (copy.name, str(manifest.get("repo", "")))
              for copy, manifest in runtime.held_copies()}
    lines: list[str] = []
    for service in fixed:
        occupant = occupants.get(service.host_port)
        if occupant is not None and occupant.project == prepared.copy.project:
            continue
        if occupant is None and runtime.port_free(service.host_port):
            continue
        lines.append(_taken_line(service, occupant, owners))
    if not lines:
        return ""
    again = " ".join(["ostler env up", *targets, "--copy NAME"])
    return "\n".join([f"the {prepared.copy.name} copy cannot take its fixed host ports:", *lines,
                      f"stop what holds them, or bring up a named copy, which takes free ports: "
                      f"`{again}`"])


def _taken_line(service: spec.Service, occupant: runtime.Occupant | None,
                owners: dict[str, tuple[str, str]]) -> str:
    port = service.host_port
    if occupant is None:
        return f"- {service.ref} needs host port {port}, which a process outside docker holds"
    if occupant.service and occupant.project in owners:
        name, repo = owners[occupant.project]
        return (f"- {occupant.service} is already running on host port {port} in the {name} "
                f"copy of {repo or occupant.project}")
    project = f" of compose project {occupant.project}" if occupant.project else ""
    return (f"- {service.ref} needs host port {port}, which container {occupant.container}"
            f"{project} holds")


def cmd_down(root: Path, *, copy_name: str = SHARED, keep_data: bool = False,
             runner: Runner = run_command, code: Path | None = None) -> EnvOutcome:
    """Stop the copy and delete its secrets, then its data and directory unless they are kept."""
    return _down(runtime.copy_for(root, copy_name, code), keep_data=keep_data, runner=runner)


def reclaim(*, keep: Copy | None = None, runner: Runner = run_command) -> list[str]:
    """Tear down every copy on this machine whose holding run is gone, then prune, and name each one."""
    gone, pruned = _reclaim(keep=keep, runner=runner)
    return [*gone, *(row["project"] for row in pruned)]


def _reclaim(*, keep: Copy | None, runner: Runner) -> tuple[list[str], list[dict[str, str]]]:
    gone: list[str] = []
    for copy, manifest in runtime.held_copies():
        if copy.shared or (keep is not None and copy.directory == keep.directory):
            continue
        if runtime.holder_alive(manifest.get("holder")):
            continue
        if _down(copy, keep_data=False, runner=runner).ok:
            gone.append(copy.project)
    return gone, prune(keep=keep, runner=runner)


def prune(*, keep: Copy | None = None, dry_run: bool = False, runner: Runner = run_command,
          now: datetime | None = None) -> list[dict[str, str]]:
    """Tear down each orphaned copy and stop each idle running one, keeping its data; name what was acted on."""
    status: runtime.ProjectStates | None = None
    acted: list[dict[str, str]] = []
    for copy, manifest in runtime.held_copies():
        if keep is not None and copy.directory == keep.directory:
            continue
        row = {"copy": copy.name, "project": copy.project, "repo": str(manifest.get("repo", ""))}
        if runtime.orphaned(manifest):
            row |= {"reason": "orphaned", "action": "remove",
                    "worktree": str(manifest.get("worktree", ""))}
            keep_data = False
        elif runtime.idle(manifest, now) and (
                status := status if status is not None else runtime.project_states(runner)
        ).running(copy.project):
            ago = runtime.used_ago(manifest, now)
            row |= {"reason": "idle", "action": "stop", "idle": _span(ago)}
            keep_data = True
        else:
            continue
        if dry_run or _down(copy, keep_data=keep_data, runner=runner).ok:
            acted.append(row)
    return acted


def _prune_line(row: dict[str, str]) -> str:
    if row["reason"] == "orphaned":
        return f"{row['project']}: orphaned, its worktree {row['worktree']} is gone; tear down and drop its data"
    return f"{row['project']}: idle for {row['idle']}; stop and keep its data"


def _span(span: timedelta | None) -> str:
    if span is None:
        return "unknown"
    minutes = int(span.total_seconds() // 60)
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 60 * 48:
        return f"{minutes // 60}h"
    return f"{minutes // (60 * 24)}d"


def cmd_prune(*, dry_run: bool = False, runner: Runner = run_command) -> EnvOutcome:
    """Tear down the orphaned copies of this machine and stop the idle ones, or only say which."""
    rows = prune(dry_run=dry_run, runner=runner)
    message = "\n".join(_prune_line(row) for row in rows) or "nothing to prune"
    return EnvOutcome(True, message, {"ok": True, "dry_run": dry_run, "pruned": rows})


def _down(copy: Copy, *, keep_data: bool, runner: Runner) -> EnvOutcome:
    if not (copy.directory / render_mod.COMPOSE_FILE).is_file():
        runtime.remove(copy)
        return EnvOutcome(True, f"{copy.name} is not up", {"ok": True, "copy": copy.name})
    outcome = Compose(copy, runner).down(keep_data=keep_data)
    if outcome.returncode != 0:
        return _fail(f"docker compose could not tear {copy.name} down (exit {outcome.returncode})",
                     copy=copy.name)
    if keep_data:
        runtime.remove_secrets(copy)
        return EnvOutcome(True, f"tore {copy.name} down and kept its data; `ostler env down "
                                f"--copy {copy.name}` drops it", {"ok": True, "copy": copy.name})
    runtime.remove(copy)
    return EnvOutcome(True, f"tore {copy.name} down", {"ok": True, "copy": copy.name})


def cmd_ls(root: Path, *, runner: Runner = run_command, code: Path | None = None) -> EnvOutcome:
    """Every service of this repo's stack with what it is and the copies running it, then the copies."""
    catalog = spec.load(root, code)
    status = runtime.project_states(runner)
    rows: list[dict[str, Any]] = []
    copy_lines: list[str] = []
    by_ref: dict[str, list[str]] = {}
    states: dict[str, str] = {}
    for copy in runtime.copies(root, code):
        manifest = runtime.read_manifest(copy.directory)
        targets = _listed(manifest, "targets")
        state = status.of(copy.project)
        states[copy.name] = state
        for ref in targets:
            by_ref.setdefault(ref, []).append(copy.name)
        rows.append({
            "copy": copy.name,
            "project": copy.project,
            "status": state,
            "status_error": status.error,
            "targets": targets,
            "rendered_at": manifest.get("rendered_at", ""),
            "addresses": read_book(copy),
        })
        copy_lines.append(f"{copy.name}  {state}  {', '.join(targets)}")
    services = [_service_row(service, by_ref.get(service.ref, [])) for service in catalog.services.values()]
    lines = _service_lines(catalog, services, states) if services else [
        f"no book has an {spec.OPS_DIR}/{spec.STACK_FILE}", *copy_lines]
    if catalog.errors:
        lines += ["", "the stack files do not fit together:", *(f"- {error}" for error in catalog.errors)]
    message = "\n".join(lines) or "no copy of this stack exists"
    return EnvOutcome(not catalog.errors, message,
                      {"ok": not catalog.errors, "copies": rows, "services": services,
                       "errors": catalog.errors})


def cmd_ls_all(*, runner: Runner = run_command, now: datetime | None = None) -> EnvOutcome:
    """Every copy on this machine, of any repo, with its worktree, state, age, last use and mark."""
    status = runtime.project_states(runner)
    moment = now or datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    for copy, manifest in runtime.held_copies():
        mark = "orphaned" if runtime.orphaned(manifest) else "idle" if runtime.idle(manifest, moment) else ""
        rendered = _stamp(manifest.get("rendered_at"))
        rows.append({
            "repo": str(manifest.get("repo", "")),
            "copy": copy.name,
            "project": copy.project,
            "worktree": str(manifest.get("worktree", "")),
            "state": status.of(copy.project),
            "rendered_at": manifest.get("rendered_at", ""),
            "age": _span(moment - rendered) if rendered else "unknown",
            "used_at": manifest.get("used_at", ""),
            "unused": _span(runtime.used_ago(manifest, moment)),
            "mark": mark,
        })
    cells = [[row["repo"], row["copy"], row["worktree"] or "unknown", row["state"],
              f"age {row['age']}", f"unused {row['unused']}", row["mark"]] for row in rows]
    widths = [max(len(cell[column]) for cell in cells) for column in range(6)] if cells else []
    lines = ["  ".join([*(cell[column].ljust(widths[column]) for column in range(6)),
                        cell[6]]).rstrip() for cell in cells]
    if rows and status.error:
        lines.append(f"state unknown: {status.error}")
    return EnvOutcome(True, "\n".join(lines) or "no copy exists on this machine",
                      {"ok": True, "copies": rows, "status_error": status.error})


def _stamp(value: object) -> datetime | None:
    try:
        then = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return then if then.tzinfo else None


def _service_row(service: spec.Service, copies: list[str]) -> dict[str, Any]:
    return {
        "ref": service.ref,
        "book": service.book,
        "name": service.name,
        "about": service.about,
        "address": service.address,
        "host_port": service.host_port,
        "copies": copies,
    }


def _service_lines(catalog: spec.Catalog, services: list[dict[str, Any]],
                   states: dict[str, str]) -> list[str]:
    cells = [(row["book"], row["ref"], _short(row["about"]), _published(row),
              ", ".join(name if states[name] == "running" else f"{name} ({states[name]})"
                        for name in row["copies"])) for row in services]
    widths = [max(len(cell[column]) for cell in cells) for column in (1, 2, 3)]
    lines: list[str] = []
    for book in sorted(catalog.books):
        owned = [cell for cell in cells if cell[0] == book]
        if not owned:
            continue
        lines.append(book)
        lines += ["  " + "  ".join(
            [cell[1].ljust(widths[0]), cell[2].ljust(widths[1]), cell[3].ljust(widths[2]),
             cell[4]]).rstrip() for cell in owned]
    return lines


def _published(row: dict[str, Any]) -> str:
    if not row["address"]:
        return ""
    return f"{row['address']} :{row['host_port']}" if row["host_port"] else str(row["address"])


def _short(about: str) -> str:
    return about if len(about) <= ABOUT_WIDTH else about[:ABOUT_WIDTH - 1].rstrip() + "…"


def cmd_address(root: Path, name: str, *, copy_name: str = SHARED,
                code: Path | None = None) -> EnvOutcome:
    """The URL the copy publishes *name* at."""
    copy = runtime.copy_for(root, copy_name, code)
    return lookup(copy, read_book(copy), name)


def lookup(copy: Copy, book: Mapping[str, str], name: str) -> EnvOutcome:
    """What *copy*'s address *book* answers for *name*."""
    if name not in book:
        known = ", ".join(sorted(book)) or "none, since it is not up"
        return _fail(f"{copy.name} publishes no `{name}` (it publishes {known})")
    return EnvOutcome(True, book[name], {"ok": True, "name": name, "url": book[name]})


def env_root(start: Path) -> Path:
    """The root `ostler env` reads its stacks under: the book home of the code at `start`."""
    from ostler.book.index import book_root

    return Path(book_root(str(start)))


def compose_argv(root: Path, args: Sequence[str], *, copy_name: str = SHARED,
                 code: Path | None = None) -> list[str] | EnvOutcome:
    """The docker compose command line for *args*, pointed at the copy."""
    copy = runtime.copy_for(root, copy_name, code)
    if not (copy.directory / render_mod.COMPOSE_FILE).is_file():
        return _fail(f"{copy.name} has not been rendered: run `ostler env up` first")
    return Compose(copy).argv(args)


def read_book(copy: Copy) -> dict[str, str]:
    try:
        return addresses.read_book(copy.directory / runtime.ADDRESSES)
    except addresses.AddressError:
        return {}


def _run_jobs(
    prepared: Prepared, jobs: list[spec.Service], produced: Path, compose: Compose,
    wait_seconds: int,
) -> str:
    copy = prepared.copy
    names = [name for job in jobs for name in job.outputs]
    secrets.write_private(produced, "".join(f"{name}=pending\n" for name in names))
    ran = [job.compose_name for job in jobs]
    outcome = compose.up(wait_seconds=wait_seconds, services=ran, once=ran)
    if outcome.returncode != 0:
        return (f"docker compose could not bring the jobs {', '.join(job.ref for job in jobs)} "
                f"up (exit {outcome.returncode}); read `ostler env compose --copy {copy.name} "
                "-- logs`")
    lines: list[str] = []
    for job in jobs:
        written = _output_lines(render_mod.outputs_dir(copy, job) / render_mod.OUTPUTS_FILE)
        absent = [name for name in job.outputs if name not in written]
        if absent:
            return (f"{job.ref} exited 0 without writing {', '.join(f'`{n}`' for n in absent)} "
                    f"to ${render_mod.OUTPUTS_VAR}")
        lines += [written[name] for name in job.outputs]
    secrets.write_private(produced, "".join(f"{line}\n" for line in lines))
    _drop_raw_outputs(copy, jobs)
    return ""


def _output_lines(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    found: dict[str, str] = {}
    for line in text.splitlines():
        for name in secrets.parse_names(line):
            found[name] = line
    return found


def _drop_raw_outputs(copy: Copy, jobs: list[spec.Service]) -> None:
    for job in jobs:
        (render_mod.outputs_dir(copy, job) / render_mod.OUTPUTS_FILE).unlink(missing_ok=True)


def _rendered(root: Path, prepared: Prepared, code: Path | None = None) -> render_mod.Rendered:
    return render_mod.render(prepared.catalog, prepared.services, prepared.copy, repo=root,
                             fixtures=prepared.fixtures, pinned=prepared.pinned, code=code)


def _missing_message(problems: list[str]) -> str:
    return ("a `${NAME}` the templates require is in no secret source:\n- "
            + "\n- ".join(problems))


def _check_problems(root: Path, catalog: spec.Catalog, runner: Runner,
                    code: Path | None = None) -> tuple[list[str], list[str]]:
    services = spec.closure(catalog, sorted(catalog.books))
    copy = runtime.copy_for(root, SHARED, code)
    try:
        rendered = render_mod.render(catalog, services, copy, repo=root,
                                     fixtures=render_mod.fixture_sets(catalog, services, []), code=code)
    except RenderError as exc:
        return [str(exc)], []
    return _name_problems(root, catalog, services, rendered, runner), _build_problems(rendered)


def _name_problems(root: Path, catalog: spec.Catalog, services: list[spec.Service],
                   rendered: render_mod.Rendered, runner: Runner) -> list[str]:
    try:
        problems = secrets.missing_names(
            rendered, catalog, services, secrets.source_for(catalog, root, runner))
    except secrets.SecretError as exc:
        return [str(exc)]
    return [f"a `${{NAME}}` the templates require is in no secret source: {line}"
            for line in problems]


def _build_problems(rendered: render_mod.Rendered) -> list[str]:
    """One line per compose service whose `build` names a context or Dockerfile the code checkout lacks."""
    base = next((path.parent for path in rendered.files if path.name == render_mod.COMPOSE_FILE), Path())
    planned = {path.resolve() for path in (*rendered.files, *rendered.copies)}
    planned_dirs = {parent for path in planned for parent in path.parents}
    problems: list[str] = []
    for block in rendered.compose.get("services", {}).values():
        build, labels = block.get("build"), block.get("labels")
        ref = labels.get("stablemate.ostler.service", "") if isinstance(labels, dict) else ""
        spec_pair = (build, "Dockerfile", False) if isinstance(build, str) else (
            (str(build.get("context", ".")), str(build.get("dockerfile") or "Dockerfile"), bool(build.get("dockerfile_inline")))
            if isinstance(build, dict) else None)
        if spec_pair is None or "://" in spec_pair[0] or spec_pair[0].startswith("git@"):
            continue
        folder, target = base / spec_pair[0], (base / spec_pair[0]) / spec_pair[1]
        has_dir = folder.is_dir() or folder.resolve() in planned_dirs
        has_file = spec_pair[2] or target.is_file() or target.resolve() in planned
        if not (has_dir and has_file):
            problems.append(f"`{ref}` builds from `{folder if not has_dir else target}`, which the code checkout lacks")
    return problems


def _write(
    root: Path, prepared: Prepared, rendered: render_mod.Rendered, *, started: bool,
    holder: int | None = None, env_files: list[Path] | None = None,
    exec_prefix: list[str] | None = None, started_by: dict[str, object] | None = None,
    worktree: str = "", holder_record: dict[str, object] | None = None,
) -> list[Path]:
    written = render_mod.write(rendered)
    previous = runtime.read_manifest(prepared.copy.directory)
    kept = previous.get("env_files", [])
    kept_prefix = previous.get("exec_prefix", [])
    written.append(runtime.write_manifest(prepared.copy, {
        "repo": str(runtime.checkout_home(root)),
        "copy": prepared.copy.name,
        "targets": [service.ref for service in prepared.services],
        "fixtures": prepared.fixtures,
        "rendered_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "started": started,
        "holder": holder_record if holder_record is not None
        else runtime.holder_stamp(holder) if holder else {},
        "env_files": [str(path) for path in env_files] if env_files is not None else kept,
        "exec_prefix": exec_prefix if exec_prefix is not None else kept_prefix,
        "worktree": worktree or previous.get("worktree", ""),
        "used_at": previous.get("used_at", ""),
        "started_by": started_by if started_by is not None else previous.get("started_by", {}),
    }))
    return written


def _summary(prepared: Prepared, **extra: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "copy": prepared.copy.name,
        "project": prepared.copy.project,
        "directory": str(prepared.copy.directory),
        "services": [service.ref for service in prepared.services],
        "fixtures": prepared.fixtures,
        **extra,
    }


def replace_process(argv: list[str], env: Mapping[str, str]) -> NoReturn:
    os.execvpe(argv[0], argv, dict(env))


def cmd_exec(
    root: Path, command: Sequence[str], *, copy_name: str = SHARED, runner: Runner = run_command,
    execute: Callable[[list[str], Mapping[str, str]], NoReturn] = replace_process,
    base: Mapping[str, str] | None = None, code: Path | None = None,
) -> EnvOutcome:
    """Replace this process with *command*, run under the secrets the stack root names."""
    catalog = spec.load(root, code)
    if catalog.errors:
        return _fail("the stack files do not fit together:\n- " + "\n- ".join(catalog.errors),
                     errors=catalog.errors)
    source = secrets.source_for(catalog, root, runner)
    try:
        files = source.files(runtime.copy_for(root, copy_name, code))
    except secrets.SecretError as exc:
        return _fail(str(exc))
    wrapper = (
        ["sh", "-c", 'set -a; . "$1"; set +a; shift; exec "$@"', "sh", str(files[0])] if files else []
    )
    execute([*source.exec_prefix(), *wrapper, *command], dict(os.environ if base is None else base))
