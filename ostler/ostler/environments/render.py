"""Render the services one bring-up needs into a single compose file and its helper files."""

from __future__ import annotations

import importlib.util
import itertools
import json
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jinja2
import yaml

from ostler._vendor.stablemate_core import books
from ostler.environments.checkout import locate
from ostler.environments.spec import Book, Catalog, Service

COMPOSE_FILE = "compose.yml"
OUTPUTS_DIR = "outputs"
OUTPUTS_FILE = "outputs.env"
OUTPUTS_VAR = "STABLEMATE_OUTPUTS"
OUTPUTS_MOUNT = "/stablemate/outputs"
OWNED_KEYS = ("depends_on", "ports", "container_name")
_NAMED_VOLUME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
STANDIN_DIR = Path(__file__).resolve().parents[2] / "docker" / "standin"
STANDIN_ADDRESS = "flags"
STANDIN_PARTS = "parts"
STANDIN_FLAGS_VAR = "STANDIN_FLAGS"
DEPENDENCIES_FILE = Path("model") / "dependencies.py"
_LOADS = itertools.count()


class RenderError(ValueError):
    """A template that does not render to a compose service ostler can place."""


@dataclass(frozen=True)
class Copy:
    """One running instance of the stack: its name, its compose project and its directory."""

    name: str
    project: str
    directory: Path

    @property
    def shared(self) -> bool:
        return self.name == SHARED


SHARED = "shared"


@dataclass
class Rendered:
    """What one bring-up writes into its copy's directory."""

    compose: dict[str, Any]
    files: dict[Path, str] = field(default_factory=dict)
    copies: dict[Path, Path] = field(default_factory=dict)
    defines: dict[str, str] = field(default_factory=dict)
    shared_dirs: list[Path] = field(default_factory=list)


def fixture_sets(catalog: Catalog, services: Sequence[Service], chosen: Sequence[str]) -> list[str]:
    """The fixture sets to load: *chosen*, or the defaults of every book *services* come from."""
    if chosen:
        declared = {name for service in services for name in service.fixtures}
        unknown = [name for name in chosen if name not in declared]
        if unknown:
            raise RenderError(f"no service in this stack declares the fixture set "
                              f"{', '.join(f'`{name}`' for name in unknown)}")
        return list(chosen)
    books = dict.fromkeys(service.book for service in services)
    return list(dict.fromkeys(
        name for book in books for name in catalog.books[book].default_fixtures))


def render(
    catalog: Catalog, services: Sequence[Service], copy: Copy, *, repo: Path,
    fixtures: Sequence[str], pinned: Mapping[str, int] | None = None, code: Path | None = None,
) -> Rendered:
    """The compose file and helper files that bring *services* up as *copy*; a named copy publishes each service of *pinned* on its host port."""
    environment = jinja2.Environment(
        undefined=jinja2.StrictUndefined, keep_trailing_newline=True, autoescape=False)
    rendered = Rendered(compose={"name": copy.project, "services": {}, "volumes": {}})
    blocks: dict[str, dict[str, Any]] = {}
    for service in services:
        context = _context(catalog, service, copy, repo=repo, fixtures=fixtures, code=code)
        _place_files(rendered, environment, service, copy, context)
        block = _block(rendered, environment, service, context)
        rendered.compose["volumes"].update(_scope_volumes(service, block))
        if service.outputs:
            _mount_outputs(rendered, service, copy, block)
        blocks[service.ref] = block
    _inject_dependencies(catalog, services, blocks, copy, pinned or {})
    for service in services:
        block = blocks[service.ref]
        depends = {
            catalog.services[need].compose_name: {"condition": _condition(
                catalog.services[need], blocks[need])}
            for need in service.needs
        }
        if depends:
            block["depends_on"] = depends
        if service.address:
            if copy.shared:
                host = str(service.host_port) if service.host_port else ""
            else:
                host = str((pinned or {}).get(service.ref, ""))
            block["ports"] = [f"127.0.0.1:{host}:{service.port}"]
        block.setdefault("labels", {})
        if isinstance(block["labels"], dict):
            block["labels"]["stablemate.ostler.service"] = service.ref
        rendered.compose["services"][service.compose_name] = block
    if not rendered.compose["volumes"]:
        del rendered.compose["volumes"]
    rendered.files[copy.directory / COMPOSE_FILE] = yaml.safe_dump(
        rendered.compose, sort_keys=False, default_flow_style=False)
    return rendered


def write(rendered: Rendered) -> list[Path]:
    """Write every rendered file and byte copy, replacing what the last render of this copy left."""
    for directory in rendered.shared_dirs:
        directory.mkdir(parents=True, exist_ok=True)
        directory.chmod(0o777)
    for target, text in rendered.files.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    for target, source in rendered.copies.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return [*rendered.files, *rendered.copies]


def outputs_dir(copy: Copy, service: Service) -> Path:
    """The host folder a job's `$STABLEMATE_OUTPUTS` file is written in."""
    return copy.directory / OUTPUTS_DIR / service.compose_name


def _mount_outputs(rendered: Rendered, service: Service, copy: Copy, block: dict[str, Any]) -> None:
    host = outputs_dir(copy, service)
    rendered.shared_dirs.append(host)
    mounts = block.setdefault("volumes", [])
    if not isinstance(mounts, list):
        raise RenderError(f"{service.define} sets `volumes` that is not a list, so ostler cannot "
                          "add the outputs mount")
    mounts.append(f"{host}:{OUTPUTS_MOUNT}")
    value = f"{OUTPUTS_MOUNT}/{OUTPUTS_FILE}"
    environment = block.setdefault("environment", {})
    if isinstance(environment, dict):
        if OUTPUTS_VAR in environment:
            raise RenderError(f"{service.define} sets `{OUTPUTS_VAR}`, which ostler writes "
                              "for a job that declares `outputs:`")
        environment[OUTPUTS_VAR] = value
    elif isinstance(environment, list):
        if any(str(item).partition("=")[0] == OUTPUTS_VAR for item in environment):
            raise RenderError(f"{service.define} sets `{OUTPUTS_VAR}`, which ostler writes "
                              "for a job that declares `outputs:`")
        environment.append(f"{OUTPUTS_VAR}={value}")
    else:
        raise RenderError(f"{service.define} sets an `environment` that is neither a mapping "
                          "nor a list")


def _place_files(
    rendered: Rendered, environment: jinja2.Environment, service: Service, copy: Copy,
    context: dict[str, Any],
) -> None:
    base = copy.directory / service.compose_name
    for target, source in service.files.items():
        if source.is_dir():
            for path in sorted(item for item in source.rglob("*") if item.is_file()):
                relative = path.relative_to(source).as_posix()
                if path.suffix == ".j2":
                    rendered.files[base / target / relative.removesuffix(".j2")] = _render_file(
                        environment, path, context)
                else:
                    rendered.copies[base / target / relative] = path
        elif source.suffix == ".j2":
            rendered.files[base / target] = _render_file(environment, source, context)
        else:
            rendered.copies[base / target] = source


def _context(
    catalog: Catalog, service: Service, copy: Copy, *, repo: Path, fixtures: Sequence[str],
    code: Path | None = None,
) -> dict[str, Any]:
    def service_name(ref: str) -> str:
        qualified = ref if ":" in ref else f"{service.book}:{ref}"
        if qualified not in catalog.services:
            raise RenderError(f"{service.ref} names `{ref}`, which no book defines")
        return catalog.services[qualified].compose_name

    files: list[Path] = []
    for name in fixtures:
        for path in service.fixtures.get(name, ()):
            found = locate(repo, path)
            if not found.is_file():
                raise RenderError(f"{service.ref} fixture set `{name}` names {path}, "
                                  "which does not exist")
            files.append(found)
    return {
        "copy": copy.name,
        "project": copy.project,
        "shared": copy.shared,
        "repo": str(repo),
        "repos": {name: str(path) for name, path in books.book_checkouts(code or repo).items()},
        "ops_dir": str(service.ops_dir),
        "env_dir": str(copy.directory),
        "dir": str(copy.directory / service.compose_name),
        "fixtures": [{"path": str(path), "name": path.name} for path in files],
        "fixture_sets": list(fixtures),
        "service": service_name,
        "standin_dir": str(STANDIN_DIR),
    }


def _render_file(environment: jinja2.Environment, template: Path, context: dict[str, Any]) -> str:
    try:
        return environment.from_string(template.read_text(encoding="utf-8")).render(**context)
    except jinja2.TemplateError as exc:
        raise RenderError(f"{template}: {exc}") from exc


def _block(
    rendered: Rendered, environment: jinja2.Environment, service: Service, context: dict[str, Any]
) -> dict[str, Any]:
    text = _render_file(environment, service.define, context)
    rendered.defines[service.ref] = text
    try:
        block = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RenderError(f"{service.define} does not render to YAML: {exc}") from exc
    if not isinstance(block, dict):
        raise RenderError(f"{service.define} does not render to one compose service mapping")
    owned = [key for key in OWNED_KEYS if key in block]
    if owned:
        raise RenderError(
            f"{service.define} sets {', '.join(f'`{key}`' for key in owned)}, which ostler "
            f"writes from stack.yml: `needs:` for the order, `address:` and `port:` for a port")
    return block


def _scope_volumes(service: Service, block: dict[str, Any]) -> dict[str, dict[str, Any]]:
    declared: dict[str, dict[str, Any]] = {}
    mounts = block.get("volumes")
    if not isinstance(mounts, list):
        return declared
    scoped: list[Any] = []
    for mount in mounts:
        if isinstance(mount, str):
            source, sep, rest = mount.partition(":")
            if sep and _NAMED_VOLUME.fullmatch(source):
                name = f"{service.compose_name}-{source}"
                declared[name] = {}
                mount = f"{name}:{rest}"
        elif isinstance(mount, dict) and mount.get("type", "volume") == "volume":
            source = str(mount.get("source") or "")
            if _NAMED_VOLUME.fullmatch(source):
                name = f"{service.compose_name}-{source}"
                declared[name] = {}
                mount = {**mount, "source": name}
        scoped.append(mount)
    block["volumes"] = scoped
    return declared


def _condition(service: Service, block: dict[str, Any]) -> str:
    if service.once:
        return "service_completed_successfully"
    if "healthcheck" in block:
        return "service_healthy"
    return "service_started"


def load_dependencies(book: Book) -> list[Any]:
    """The flags, event streams and HTTP services the book's `model/dependencies.py` holds as module-level values."""
    return [value for path in dependency_files(book) for value in _load_dependency_file(path)]


def dependency_files(book: Book) -> list[Path]:
    """The `model/dependencies.py` of the book, and of each service book one level below a stack root."""
    own = book.directory / DEPENDENCIES_FILE
    if own.is_file():
        return [own]
    if (book.directory / "service.py").is_file() or not book.directory.is_dir():
        return []
    return sorted(child / DEPENDENCIES_FILE for child in book.directory.iterdir()
                  if (child / "service.py").is_file() and (child / DEPENDENCIES_FILE).is_file())


def _load_dependency_file(path: Path) -> list[Any]:
    from ostler.book.dependencies import EventStream, Flag, HttpService

    name = f"_ostler_book_dependencies_{next(_LOADS)}"
    saved = list(sys.path)
    sys.path.insert(0, str(path.parent.parent))
    try:
        found = importlib.util.spec_from_file_location(name, path)
        if found is None or found.loader is None:
            raise ImportError("no loader")
        module = importlib.util.module_from_spec(found)
        sys.modules[name] = module
        found.loader.exec_module(module)
    except Exception as exc:
        raise RenderError(f"{path} does not load: {type(exc).__name__}: {exc}") from exc
    finally:
        sys.modules.pop(name, None)
        sys.path[:] = saved
    kinds = (Flag, EventStream, HttpService)
    return [value for value in vars(module).values() if isinstance(value, kinds)]


def _inject_dependencies(
    catalog: Catalog, services: Sequence[Service], blocks: dict[str, dict[str, Any]],
    copy: Copy, pinned: Mapping[str, int],
) -> None:
    from ostler.book.dependencies import Flag

    for book_name in dict.fromkeys(service.book for service in services):
        book = catalog.books[book_name]
        files = dependency_files(book)
        path = files[0] if len(files) == 1 else book.directory / "*" / DEPENDENCIES_FILE
        flags = [item for item in load_dependencies(book) if isinstance(item, Flag)]
        if not flags:
            continue
        stack = [service for service in catalog.services.values() if service.book == book_name]
        addresses = {service.address for service in stack if service.address}
        for flag in flags:
            for part in flag.settings:
                if part not in addresses:
                    raise RenderError(f"{path} names the part `{part}` for flag `{flag.key}`, "
                                      f"which no service in the {book_name} stack publishes as `address:`")
        standins = [service for service in stack if service.address == STANDIN_ADDRESS]
        if not standins:
            raise RenderError(f"{path} declares flags, but the {book_name} stack has no stand-in: "
                              f"add a service with `address: {STANDIN_ADDRESS}` to its stack.yml")
        standin = standins[0]
        if not standin.port:
            raise RenderError(f"{standin.ref} is the stand-in but names no `port:`")
        wanted = [(service, flag) for service in services if service.book == book_name
                  for flag in flags if service.address in flag.settings]
        if not wanted:
            continue
        if standin.ref not in blocks:
            raise RenderError(f"{path} declares flags that {wanted[0][0].ref} reads, "
                              f"but {standin.ref} is not in this bring-up: add it to that service's `needs:`")
        inside = f"http://{standin.compose_name}:{standin.port}/{STANDIN_PARTS}"
        bound = {(service.ref, flag.settings[service.address]): (service, flag.key)
                 for service, flag in wanted}
        for (_, key), (service, flag_key) in bound.items():
            base = _published(standin, copy, pinned, service, path) if service.browser else inside
            _set_environment(
                blocks[service.ref], service, key, f"{base}/{service.address}",
                f"{path} for flag `{flag_key}`")
        listing = json.dumps(list({flag.key: {"key": flag.key, "values": list(flag.values)}
                                   for flag in flags}.values()))
        _set_environment(blocks[standin.ref], standin, STANDIN_FLAGS_VAR, listing, str(path))


def _published(standin: Service, copy: Copy, pinned: Mapping[str, int], reader: Service, path: Path) -> str:
    """The stand-in's address as this machine publishes it, for a part whose code runs in the browser."""
    port = standin.host_port if copy.shared else pinned.get(standin.ref, 0)
    if not port:
        raise RenderError(f"{reader.ref} runs in the browser and reads a flag {path} declares, so it needs the stand-in "
                          f"{standin.ref} on a host port known before the bring-up: give the stand-in `host-port:` and bring up the shared copy")
    return f"{standin.scheme}://{standin.host}:{port}/{STANDIN_PARTS}"


def _set_environment(
    block: dict[str, Any], service: Service, key: str, value: str, source: str
) -> None:
    environment = block.setdefault("environment", {})
    if isinstance(environment, dict):
        taken = key in environment
        if not taken:
            environment[key] = value
    elif isinstance(environment, list):
        taken = any(str(item).partition("=")[0] == key for item in environment)
        if not taken:
            environment.append(f"{key}={value}")
    else:
        raise RenderError(f"{service.define} sets an `environment` that is neither a mapping "
                          "nor a list")
    if taken:
        raise RenderError(f"{service.define} sets `{key}`, which {source} binds: "
                          "the book owns that address")
