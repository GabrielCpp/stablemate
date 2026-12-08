"""What a book's dependencies do to a bring-up: the flags and HTTP services its `model/dependencies.py` names, and the
settings of each part that reads one, pointed at the stand-in."""

from __future__ import annotations

import importlib.util
import itertools
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler.environments.spec import Book, Catalog, Service

if TYPE_CHECKING:
    from ostler.environments.render import Copy

STANDIN_DIR = Path(__file__).resolve().parents[1] / "standin"
STANDIN_ADDRESS = "flags"
AWS_ADDRESS = "aws"
STANDIN_NAME = "standin"
STANDIN_PORT = 8080
STANDIN_TEMPLATE = STANDIN_DIR / "service.yml.j2"
STANDIN_PARTS = "parts"
STANDIN_FLAGS_VAR = "STANDIN_FLAGS"
STANDIN_SERVICES_VAR = "STANDIN_SERVICES"
STANDIN_SERVICES_ROUTE = "services"
DEPENDENCIES_FILE = Path("model") / "dependencies.py"
_LOADS = itertools.count()


class RenderError(ValueError):
    """A template that does not render to a compose service ostler can place."""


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


def add_standins(catalog: Catalog) -> None:
    """Gives each book that declares a flag or an HTTP service the stand-in its parts read, and makes each of those parts
    need it. A book whose stack.yml publishes `address: flags` already has one."""
    from ostler.book.dependencies import Flag, HttpService

    for book in list(catalog.books.values()):
        stack = [catalog.services[ref] for ref in book.services]
        if any(service.address == STANDIN_ADDRESS for service in stack):
            continue
        try:
            declared = [item for item in load_dependencies(book) if isinstance(item, (Flag, HttpService))]
        except RenderError as exc:
            catalog.errors.append(str(exc))
            continue
        if not declared:
            continue
        standin = Service(book=book.name, name=STANDIN_NAME, ops_dir=STANDIN_DIR, define=STANDIN_TEMPLATE,
                          about="the ostler stand-in, which serves the book's flags and forwards and records its HTTP services",
                          address=STANDIN_ADDRESS, port=STANDIN_PORT)
        if standin.ref in catalog.services:
            catalog.errors.append(f"{book.ops_dir / 'stack.yml'}: service `{STANDIN_NAME}` is the name ostler gives the "
                                  "stand-in it adds for the book's flags and HTTP services: rename it")
            continue
        catalog.services[standin.ref] = standin
        parts = {part for item in declared for part in item.settings}
        for service in stack:
            if service.name in parts:
                catalog.services[service.ref] = replace(service, needs=(*service.needs, standin.ref))
        catalog.books[book.name] = replace(book, services=(*book.services, standin.ref))


def added_standin(service: Service) -> bool:
    """Whether ostler added the service as a book's stand-in, so that ostler picks its host port."""
    return service.define == STANDIN_TEMPLATE


def standin_ports(services: Sequence[Service], copy: Copy) -> dict[str, int]:
    """A host port for each stand-in ostler added: the one its copy published it on last, else a free one."""
    from ostler.environments.runtime import ADDRESSES, free_port
    from ostler.qa import addresses

    try:
        published = addresses.read_book(copy.directory / ADDRESSES).get("flags", "").rpartition(":")[2]
    except addresses.AddressError:
        published = ""
    return {service.ref: int(published) if published.isdigit() else free_port()
            for service in services if added_standin(service)}


def inject_dependencies(
    catalog: Catalog, services: Sequence[Service], blocks: dict[str, dict[str, Any]],
    copy: Copy, pinned: Mapping[str, int],
) -> None:
    from ostler.book.dependencies import EventStream, Flag, HttpService

    for book_name in dict.fromkeys(service.book for service in services):
        book = catalog.books[book_name]
        files = dependency_files(book)
        path = files[0] if len(files) == 1 else book.directory / "*" / DEPENDENCIES_FILE
        declared = load_dependencies(book)
        flags = [item for item in declared if isinstance(item, Flag)]
        called = [item for item in declared if isinstance(item, HttpService)]
        streams = [item for item in declared if isinstance(item, EventStream)]
        if not flags and not called and not streams:
            continue
        stack = [service for service in catalog.services.values() if service.book == book_name]
        names = {service.name for service in stack}
        unknown = [(named, kind, part, setting) for named, kind in [*((f, "flag") for f in flags),
                   *((c, "HTTP service") for c in called), *((e, "event stream") for e in streams)]
                   for part, setting in named.settings.items() if part not in names]
        programs = {program for file in files for program in _programs(file.parent.parent)} if unknown else set()
        for named, kind, part, setting in [u for u in unknown if u[2] not in programs]:
            where = next((file for file in files if named in _load_dependency_file(file)), path)
            raise RenderError(f"{where} names the part `{part}` for the setting {setting} of {kind} `{named}`, which is "
                              f"no service in the {book_name} stack.yml and no CLI program")
        mine = [service for service in services if service.book == book_name]
        _point_at_emulator(stack, mine, blocks, streams, path, book_name)
        wanted = [(service, flag) for service in mine for flag in flags if service.name in flag.settings]
        bound = [(service, http) for service in mine for http in called if service.name in http.settings]
        if not wanted and not bound:
            continue
        standin = _standin(stack, blocks, path, book_name, (wanted or bound)[0][0])
        inside = f"http://{standin.compose_name}:{standin.port}"
        once = {(service.ref, flag.settings[service.name]): (service, flag) for service, flag in wanted}
        for service, flag in once.values():
            base = _published(standin, copy, pinned, service, path) if service.browser else inside
            _set_environment(blocks[service.ref], service, flag.settings[service.name],
                             f"{base}/{STANDIN_PARTS}/{service.name}", f"{path} for flag `{flag.key}`")
        forwarded: list[dict[str, str]] = []
        for service, http in bound:
            base = _published(standin, copy, pinned, service, path) if service.browser else inside
            setting = http.settings[service.name]
            upstream = _replace_environment(blocks[service.ref], service, setting,
                                            f"{base}/{STANDIN_SERVICES_ROUTE}/{http.name}/{STANDIN_PARTS}/{service.name}",
                                            f"{path} for HTTP service `{http.name}`")
            forwarded.append({"service": http.name, "part": service.name, "upstream": upstream})
        if flags:
            listing = json.dumps(list({flag.key: {"key": flag.key, "values": list(flag.values)}
                                       for flag in flags}.values()))
            _set_environment(blocks[standin.ref], standin, STANDIN_FLAGS_VAR, listing, str(path))
        if forwarded:
            _set_environment(blocks[standin.ref], standin, STANDIN_SERVICES_VAR, json.dumps(forwarded), str(path))


def _programs(directory: Path) -> set[str]:
    """The programs a command book in `directory` runs, read only when a part names no stack service."""
    from ostler.book.command import Command

    top = next((folder for folder in directory.parents if folder.name == "services"), None)
    if top is None or not (directory / "service.py").is_file():
        return set()
    saved, cached = list(sys.path), {n: sys.modules.pop(n) for n in list(sys.modules) if n.split(".")[0] == top.name}
    sys.path.insert(0, str(top.parent))
    try:
        service = importlib.import_module(".".join(directory.relative_to(top.parent).parts) + ".service").service
    except Exception as exc:
        raise RenderError(f"{directory / 'service.py'} does not load: {type(exc).__name__}: {exc}") from exc
    finally:
        sys.path[:] = saved
        for name in [n for n in sys.modules if n.split(".")[0] == top.name]:
            del sys.modules[name]
        sys.modules.update(cached)
    return {e.program for e in service.endpoints if isinstance(e, type) and issubclass(e, Command)}


def _point_at_emulator(stack: Sequence[Service], mine: Sequence[Service], blocks: dict[str, dict[str, Any]],
                       streams: Sequence[Any], path: Path, book_name: str) -> None:
    """Points each part's event stream setting at the stack's AWS emulator, the service published as `address: aws`."""
    if not streams:
        return
    emulators = [service for service in stack if service.address == AWS_ADDRESS]
    if not emulators or not emulators[0].port:
        raise RenderError(f"{path} declares the event stream `{streams[0]}`, and the {book_name} stack.yml has no service "
                          f"at `address: {AWS_ADDRESS}` with a `port:` to carry its bus: add the AWS emulator to the stack")
    emulator = f"http://{emulators[0].compose_name}:{emulators[0].port}"
    for service in mine:
        for stream in streams:
            if service.name in stream.settings:
                _set_environment(blocks[service.ref], service, stream.settings[service.name], emulator,
                                 f"{path} for event stream `{stream}`")


def _standin(stack: Sequence[Service], blocks: Mapping[str, Any], path: Path, book_name: str, reader: Service) -> Service:
    """The stack's stand-in, which must be in the bring-up of a part that reads a dependency."""
    standins = [service for service in stack if service.address == STANDIN_ADDRESS]
    if not standins:
        raise RenderError(f"{path} declares dependencies, but the {book_name} stack has no stand-in: "
                          f"add a service with `address: {STANDIN_ADDRESS}` to its stack.yml")
    standin = standins[0]
    if not standin.port:
        raise RenderError(f"{standin.ref} is the stand-in but names no `port:`")
    if standin.ref not in blocks:
        raise RenderError(f"{path} declares dependencies that {reader.ref} reads, "
                          f"but {standin.ref} is not in this bring-up: add it to that service's `needs:`")
    return standin


def _published(standin: Service, copy: Copy, pinned: Mapping[str, int], reader: Service, path: Path) -> str:
    """The stand-in's address as this machine publishes it, for a part whose code runs in the browser."""
    port = (standin.host_port if copy.shared else 0) or pinned.get(standin.ref, 0)
    if not port:
        raise RenderError(f"{reader.ref} runs in the browser and reads a dependency {path} declares, so it needs the stand-in "
                          f"{standin.ref} on a host port known before the bring-up: give the stand-in `host-port:` and bring up the shared copy")
    return f"{standin.scheme}://{standin.host}:{port}"


def _replace_environment(block: dict[str, Any], service: Service, key: str, value: str, source: str) -> str:
    """Puts the stand-in's address in the setting and returns the address the template gave it, which the stand-in
    forwards to."""
    environment = block.get("environment")
    if isinstance(environment, dict) and environment.get(key):
        upstream = str(environment[key])
        environment[key] = value
        return upstream
    if isinstance(environment, list):
        for index, item in enumerate(environment):
            name, sep, given = str(item).partition("=")
            if name == key and sep and given:
                environment[index] = f"{key}={value}"
                return given
    raise RenderError(f"{service.define} does not set `{key}`, which {source} binds: the stand-in forwards each request "
                      "to the address the template gives it, so set it to the local service's address")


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
