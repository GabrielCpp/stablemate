"""What a book's dependencies do to a bring-up: the flags and HTTP services its `model/dependencies.py` names, and the
settings of each part that reads one, pointed at the stand-in."""

from __future__ import annotations

import importlib.util
import itertools
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler.environments.spec import Book, Catalog, Service

if TYPE_CHECKING:
    from ostler.environments.render import Copy

STANDIN_DIR = Path(__file__).resolve().parents[1] / "standin"
STANDIN_ADDRESS = "flags"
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


def inject_dependencies(
    catalog: Catalog, services: Sequence[Service], blocks: dict[str, dict[str, Any]],
    copy: Copy, pinned: Mapping[str, int],
) -> None:
    from ostler.book.dependencies import Flag, HttpService

    for book_name in dict.fromkeys(service.book for service in services):
        book = catalog.books[book_name]
        files = dependency_files(book)
        path = files[0] if len(files) == 1 else book.directory / "*" / DEPENDENCIES_FILE
        declared = load_dependencies(book)
        flags = [item for item in declared if isinstance(item, Flag)]
        called = [item for item in declared if isinstance(item, HttpService)]
        if not flags and not called:
            continue
        stack = [service for service in catalog.services.values() if service.book == book_name]
        addresses = {service.address for service in stack if service.address}
        for named, kind in [*((f, "flag") for f in flags), *((c, "HTTP service") for c in called)]:
            for part in named.settings:
                if part not in addresses:
                    raise RenderError(f"{path} names the part `{part}` for {kind} `{named}`, "
                                      f"which no service in the {book_name} stack publishes as `address:`")
        wanted = [(service, flag) for service in services if service.book == book_name
                  for flag in flags if service.address in flag.settings]
        bound = [(service, http) for service in services if service.book == book_name
                 for http in called if service.address in http.settings]
        if not wanted and not bound:
            continue
        standin = _standin(stack, blocks, path, book_name, (wanted or bound)[0][0])
        inside = f"http://{standin.compose_name}:{standin.port}"
        once = {(service.ref, flag.settings[service.address]): (service, flag) for service, flag in wanted}
        for service, flag in once.values():
            base = _published(standin, copy, pinned, service, path) if service.browser else inside
            _set_environment(blocks[service.ref], service, flag.settings[service.address],
                             f"{base}/{STANDIN_PARTS}/{service.address}", f"{path} for flag `{flag.key}`")
        forwarded: list[dict[str, str]] = []
        for service, http in bound:
            base = _published(standin, copy, pinned, service, path) if service.browser else inside
            setting = http.settings[service.address]
            upstream = _replace_environment(blocks[service.ref], service, setting,
                                            f"{base}/{STANDIN_SERVICES_ROUTE}/{http.name}/{STANDIN_PARTS}/{service.address}",
                                            f"{path} for HTTP service `{http.name}`")
            forwarded.append({"service": http.name, "part": service.address, "upstream": upstream})
        if flags:
            listing = json.dumps(list({flag.key: {"key": flag.key, "values": list(flag.values)}
                                       for flag in flags}.values()))
            _set_environment(blocks[standin.ref], standin, STANDIN_FLAGS_VAR, listing, str(path))
        if forwarded:
            _set_environment(blocks[standin.ref], standin, STANDIN_SERVICES_VAR, json.dumps(forwarded), str(path))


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
    port = standin.host_port if copy.shared else pinned.get(standin.ref, 0)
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
