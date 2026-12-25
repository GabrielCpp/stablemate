"""Format 1 local-stack discovery, validation, and leased copy lifecycle."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, StrictUndefined, TemplateError

from ostler._vendor.stablemate_core import books, config
from ostler.environments import commands, runtime
from ostler.environments.render import SHARED, Copy
from ostler.qa import addresses
from ostler.servicebook.shell import run
from ostler.servicebook.stack import Stack, StackError, Told, read_stack
from ostler.stack_detect import V1_ROOT_KEYS, V1_SERVICE_KEYS, is_v1_stack, scoped_repos


def v1_stack_files(root: Path, code: Path | None = None) -> list[Path]:
    """Every Format 1 `stack/stack.yml` in scope under *root*."""
    base = root / "services"
    if not base.is_dir():
        return []
    if not books.namespaced(root):
        candidate = base / "stack" / "stack.yml"
        return [candidate] if is_v1_stack(candidate) else []
    known = scoped_repos(root, code)
    found: list[Path] = []
    for child in sorted(base.iterdir()):
        if not child.is_dir() or child.name.startswith((".", "_")):
            continue
        if known is not None and child.name not in known:
            continue
        candidate = child / "stack" / "stack.yml"
        if is_v1_stack(candidate):
            found.append(candidate)
    return found


def v1_repo_name(root: Path, stack_file: Path) -> str:
    if books.namespaced(root):
        return stack_file.parent.parent.name
    return root.name.lower()


def repositories_for(root: Path, code: Path | None = None) -> dict[str, Path]:
    found = dict(books.book_checkouts(code or Path.cwd()))
    if code is not None and not books.namespaced(code):
        found[config.repository_name(code)] = code
    if not books.namespaced(root):
        found.setdefault(root.name, root)
    return books.by_folder(found)


def stack_for(
    root: Path,
    stack_file: Path,
    *,
    copy_name: str = SHARED,
    code: Path | None = None,
    copy: Copy | None = None,
    fallback_repositories: Mapping[str, Path] | None = None,
) -> Stack:
    target = copy or runtime.copy_for(root, copy_name, code)
    manifest = runtime.read_manifest(target.directory)
    repos: dict[str, Path] = {}
    recorded = manifest.get("repositories")
    if isinstance(recorded, Mapping):
        for name, value in recorded.items():
            if isinstance(name, str) and isinstance(value, str) and value:
                repos[name] = Path(value)
    if fallback_repositories:
        repos.update(fallback_repositories)
    repos.update(repositories_for(root, code))
    return read_stack(
        stack_file,
        repos,
        runtime.home(),
        copy_dir=target.directory,
        project_name=target.project,
    )


def _shown(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def check_file(root: Path, stack_file: Path, *, code: Path | None = None) -> tuple[list[str], list[str], list[str]]:
    """Validate one Format 1 `stack.yml`; return `(service_refs, errors, build_problems)`."""
    where = _shown(root, stack_file)
    repo = v1_repo_name(root, stack_file)
    errors: list[str] = []
    builds: list[str] = []
    try:
        raw = yaml.safe_load(stack_file.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [], [f"{where}: {exc}"], []
    if not isinstance(raw, dict):
        return [], [f"{where}: is not a mapping with a `services:` key"], []
    for key in sorted(str(k) for k in raw):
        if key not in V1_ROOT_KEYS:
            errors.append(f"{where}: `{key}` is not a stack key ({', '.join(sorted(V1_ROOT_KEYS))})")
    seeds = raw.get("seeds")
    if seeds is not None:
        if not isinstance(seeds, Mapping):
            errors.append(f"{where}: `seeds:` must be a mapping")
        else:
            for sname, body in seeds.items():
                if not isinstance(body, Mapping) or not str(body.get("why") or "").strip():
                    errors.append(f"{where}: seed job `{sname}` must state a non-empty `why`")
    services = raw.get("services")
    if not isinstance(services, Mapping) or not services:
        errors.append(f"{where}: `services:` must be a non-empty mapping")
        return [], errors, []
    names = set(str(k) for k in services)
    refs: list[str] = []
    repos = repositories_for(root, code)
    repo_checkout = repos.get(repo)
    engine = Environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)
    sample_secrets = {str(k): "placeholder" for k in (raw.get("generates") or ())}
    sample_addresses = {
        str(body["address"]): f"{body.get('scheme', 'http')}://{body['address']}.localhost:18000"
        for body in services.values()
        if isinstance(body, Mapping) and body.get("address")
    }
    sample_values: dict[str, Any] = {
        "repo": str(repo_checkout) if repo_checkout else "/repo",
        "repos": {**({repo: "/repo"} if repo_checkout is None else {}), **{k: str(v) for k, v in repos.items()}},
        "dir": "/copy",
        "certificate": "/copy/gate/cert.pem",
        "address": sample_addresses,
        "output": Told(),
        "secret": sample_secrets,
        "port": 18000,
    }
    for sname, body in services.items():
        name = str(sname)
        refs.append(f"{repo}:{name}")
        if not isinstance(body, Mapping):
            errors.append(f"{where}: service `{name}` must be a mapping")
            continue
        for key in sorted(str(k) for k in body):
            if key not in V1_SERVICE_KEYS:
                errors.append(f"{where}: service `{name}`: `{key}` is not a service key ({', '.join(sorted(V1_SERVICE_KEYS))})")
        if not str(body.get("about") or "").strip():
            errors.append(f"{where}: service `{name}`: missing `about:`")
        for need in body.get("needs") or ():
            if str(need) not in names:
                errors.append(f"{where}: service `{name}` needs unknown service `{need}`")
        for path, target in (body.get("forwards") or {}).items():
            if str(target).partition("/")[0] not in sample_addresses:
                errors.append(f"{where}: service `{name}` forwards `{path}` to unknown address `{target}`")
        define = str(body.get("define") or f"services/{name}.yml.j2")
        tpl = stack_file.parent / define
        if not tpl.is_file():
            errors.append(f"{where}: service `{name}`: missing template `{define}`")
            continue
        try:
            rendered = engine.from_string(tpl.read_text(encoding="utf-8")).render(sample_values)
            parsed = yaml.safe_load(rendered)
        except (OSError, TemplateError, yaml.YAMLError) as exc:
            errors.append(f"{where}: service `{name}` template `{define}`: {exc}")
            continue
        if repo_checkout is not None and isinstance(parsed, Mapping):
            build = parsed.get("build")
            ctx = build if isinstance(build, str) else build.get("context") if isinstance(build, Mapping) else None
            if isinstance(ctx, str) and ctx and not ctx.startswith("/copy") and not Path(ctx).exists():
                builds.append(f"{repo}:{name}: build path `{ctx}` does not exist")
            if isinstance(build, Mapping) and isinstance(build.get("dockerfile"), str) and isinstance(ctx, str) and not ctx.startswith("/copy"):
                df = Path(ctx) / build["dockerfile"]
                if Path(ctx).exists() and not df.is_relative_to("/copy") and not df.is_file():
                    builds.append(f"{repo}:{name}: dockerfile `{df}` does not exist")
    return refs, errors, builds


def check_all(root: Path, code: Path | None = None) -> dict[str, Any]:
    books_found: list[str] = []
    services: list[str] = []
    errors: list[str] = []
    builds: list[str] = []
    for stack_file in v1_stack_files(root, code):
        repo = v1_repo_name(root, stack_file)
        refs, file_errors, file_builds = check_file(root, stack_file, code=code)
        books_found.append(repo)
        services.extend(refs)
        errors.extend(file_errors)
        builds.extend(file_builds)
    errors.extend(builds)
    return {"books": sorted(books_found), "services": sorted(services), "errors": errors, "build_problems": builds}


def renew(root: Path, stack: Stack) -> None:
    """Starts a running copy again with none of its data, under the holder it had."""
    held = runtime.read_manifest(stack.copy)
    copy = Copy(name=str((held or {}).get("copy") or SHARED), project=stack.copy.name, directory=stack.copy)
    stack.down()
    stack.up()
    write_v1_metadata(root, stack, copy, holder=None, cwd=None, started=True, previous_manifest=held)


def write_v1_metadata(
    root: Path,
    stack: Stack,
    copy: Copy,
    *,
    holder: int | None,
    cwd: Path | None,
    started: bool,
    previous_manifest: Mapping[str, object] | None = None,
) -> dict[str, str]:
    repo = v1_repo_name(root, stack.file)
    book = stack.addresses() if started else {}
    if started:
        hosts = {f"{part.name}:{stack.port(part)}": f"localhost:{stack.port(part)}" for part in stack.answering()}
        addresses.write_books({copy.directory / runtime.ADDRESSES: book, copy.directory / runtime.HOSTS: hosts})
    now = datetime.now(UTC).isoformat()
    kept_worktree = str(previous_manifest.get("worktree") or "") if previous_manifest else ""
    worktree = runtime.worktree_of(cwd) if cwd is not None else (kept_worktree or runtime.worktree_of(Path.cwd()))
    manifest: dict[str, object] = {
        "repo": str(runtime.checkout_home(root)),
        "copy": copy.name,
        "project": stack.project if started else copy.project,
        "format": 1,
        "repository": repo,
        "repositories": {k: str(v) for k, v in stack.repositories.items()},
        "stack_file": str(stack.file),
        "targets": [f"{repo}:{name}" for name in stack.parts],
        "rendered_at": now,
        "used_at": now,
        "worktree": worktree,
    }
    if not copy.shared:
        if holder is None and previous_manifest and previous_manifest.get("holder") is not None:
            manifest["holder"] = previous_manifest["holder"]
            if previous_manifest.get("started_by") is not None:
                manifest["started_by"] = previous_manifest["started_by"]
            else:
                manifest["started_by"] = previous_manifest["holder"]
        else:
            pid = holder or runtime.holder_from_env() or os.getpid()
            manifest["holder"] = runtime.holder_stamp(pid)
            manifest["started_by"] = runtime.holder_stamp(pid)
    elif holder:
        manifest["started_by"] = runtime.holder_stamp(holder)
    elif previous_manifest and previous_manifest.get("started_by") is not None:
        manifest["started_by"] = previous_manifest["started_by"]
    runtime.write_manifest(copy, manifest)
    return book


def up_v1(
    root: Path,
    stack_file: Path,
    *,
    copy_name: str = SHARED,
    fresh: bool = False,
    wait_seconds: int = commands.DEFAULT_WAIT_SECONDS,
    holder: int | None = None,
    code: Path | None = None,
    cwd: Path | None = None,
) -> commands.EnvOutcome:
    copy = runtime.copy_for(root, copy_name, code)
    previous = runtime.read_manifest(copy.directory) if fresh else {}
    prev_repos: dict[str, Path] = {}
    recorded = previous.get("repositories")
    if isinstance(recorded, Mapping):
        for name, value in recorded.items():
            if isinstance(name, str) and isinstance(value, str) and value:
                prev_repos[name] = Path(value)
    try:
        stack = stack_for(
            root,
            stack_file,
            copy_name=copy_name,
            code=code,
            copy=copy,
            fallback_repositories=prev_repos or None,
        )
        if fresh:
            stack.down()
        stack.up(wait_seconds=wait_seconds, refresh=True)
    except StackError as exc:
        return commands.EnvOutcome(False, str(exc), {"ok": False, "copy": copy.name})
    meta_cwd = cwd or (code if code is not None and not books.namespaced(code) else (None if previous.get("worktree") else code))
    book = write_v1_metadata(
        root,
        stack,
        copy,
        holder=holder,
        cwd=meta_cwd,
        started=True,
        previous_manifest=previous if fresh else None,
    )
    entry = next((book[part.address] for part in reversed(list(stack.parts.values())) if part.address and part.address in book), "")
    lines = [f"{name}: {url}" for name, url in sorted(book.items())]
    return commands.EnvOutcome(
        True,
        "\n".join([f"{copy.name} is up", *lines]),
        {
            "ok": True,
            "copy": copy.name,
            "project": stack.project,
            "format": 1,
            "addresses": book,
            "address_book": str(copy.directory / runtime.ADDRESSES),
            "entry_url": entry,
            "targets": [f"{v1_repo_name(root, stack_file)}:{name}" for name in stack.parts],
        },
    )


def is_v1_copy(copy: Copy) -> bool:
    manifest = runtime.read_manifest(copy.directory)
    return manifest.get("format") == 1 or (copy.directory / "state.json").is_file()


def is_up_v1(copy: Copy) -> bool:
    state_file = copy.directory / "state.json"
    if not state_file.is_file():
        return False
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(state, dict) or not isinstance(state.get("ports"), dict) or "gate" not in state["ports"]:
        return False
    return Stack(copy.directory / "stack.yml", {}, copy.directory.parent, state=state, copy_dir=copy.directory)._runs()


def down_v1(copy: Copy, *, keep_data: bool = False) -> commands.EnvOutcome:
    state_file = copy.directory / "state.json"
    compose_file = copy.directory / "compose.yml"
    if not state_file.is_file() and not compose_file.is_file():
        runtime.remove(copy)
        return commands.EnvOutcome(True, f"{copy.name} is not up", {"ok": True, "copy": copy.name})
    project = copy.project
    if state_file.is_file():
        try:
            project = str(json.loads(state_file.read_text(encoding="utf-8")).get("project") or project)
        except (OSError, json.JSONDecodeError):
            pass
    left = run(["docker", "ps", "-aq", "--filter", f"network={project}_default"]).out.split()
    if left:
        run(["docker", "rm", "-f", "-v", *left])
    if compose_file.is_file():
        args = ["docker", "compose", "-f", str(compose_file), "down", "--remove-orphans", "--timeout", "1"]
        if not keep_data:
            args.insert(5, "--volumes")
        done = run(args, timeout=120)
        if done.code != 0:
            return commands.EnvOutcome(False, f"docker compose could not tear {copy.name} down (exit {done.code})", {"ok": False, "copy": copy.name})
    if keep_data:
        for secret in ("secrets.env", "state.json"):
            (copy.directory / secret).unlink(missing_ok=True)
        return commands.EnvOutcome(True, f"tore {copy.name} down and kept its data", {"ok": True, "copy": copy.name})
    shutil.rmtree(copy.directory, ignore_errors=True)
    if copy.directory.exists():
        run(["docker", "run", "--rm", "-v", f"{copy.directory}:/copy", "python:3.12-slim", "sh", "-c", "rm -rf /copy/*"])
        shutil.rmtree(copy.directory, ignore_errors=True)
    return commands.EnvOutcome(True, f"tore {copy.name} down", {"ok": True, "copy": copy.name})


def render_v1(root: Path, stack_file: Path, *, copy_name: str = SHARED, code: Path | None = None, cwd: Path | None = None) -> commands.EnvOutcome:
    copy = runtime.copy_for(root, copy_name, code)
    try:
        stack = stack_for(root, stack_file, copy_name=copy_name, code=code, copy=copy)
        stack._prepare()
        stack._render()
    except StackError as exc:
        return commands.EnvOutcome(False, str(exc), {"ok": False, "copy": copy.name})
    write_v1_metadata(root, stack, copy, holder=None, cwd=cwd or code, started=False)
    return commands.EnvOutcome(True, f"rendered {copy.name} into {copy.directory}", {"ok": True, "copy": copy.name, "directory": str(copy.directory), "format": 1})


def ls_v1(root: Path, *, code: Path | None = None, by_ref: Mapping[str, list[str]] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    lines: list[str] = []
    for stack_file in v1_stack_files(root, code):
        repo = v1_repo_name(root, stack_file)
        try:
            stack = read_stack(stack_file, {}, runtime.home())
        except (OSError, StackError, yaml.YAMLError, KeyError):
            continue
        lines.append(f"{repo} (format 1)")
        for part in stack.parts.values():
            ref = f"{repo}:{part.name}"
            copies = list((by_ref or {}).get(ref, ()))
            rows.append({"ref": ref, "book": repo, "name": part.name, "about": part.about, "address": part.address or "", "copies": copies})
            suffix = f"  [{', '.join(copies)}]" if copies else ""
            lines.append(f"  {part.name:<22} {part.about}{suffix}")
    return rows, lines
