"""Immutable graph value objects, book discovery sources, and operation matchers."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TypeGuard

from ostler.book.asked import Asked
from ostler.book.command import Command
from ostler.book.dependencies import Invoke
from ostler.book.eventmap import Books
from ostler.book.http import Endpoint
from ostler.book.index import services_of
from ostler.book.mobilesurface import MobileSurface
from ostler.book.pagesurface import PageSurface
from ostler.book.platform import Resource
from ostler.book.routing import Route, Router
from ostler.book.rpc import Rpc
from ostler.book.screen import Screen
from ostler.book.service import Service

PARAMETER = re.compile(r"\{[^{}/]+\}")
THIRD_PARTY_PREFIX = "services.third_party."


@dataclass(frozen=True)
class Ask:
    """One HTTP request a screen or platform resource declares."""

    module: str
    asker: type[Screen] | type[Resource]
    method: str
    path: str
    text: str


@dataclass(frozen=True)
class Link:
    """An HTTP ask resolved through calls, listens or routers to matching endpoints."""

    ask: Ask
    host: str
    router: type[Router] | None
    route: Route | None
    answers: tuple[tuple[str, type[Endpoint]], ...]
    path: str = ""
    router_in: str = ""


@dataclass(frozen=True)
class Edge:
    """One resolved cross-book dependency edge."""

    kind: str
    source_book: str
    source_element: str
    target_book: str
    target_element: str
    call: str
    via: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "source": f"{self.source_book}:{self.source_element}",
            "target": f"{self.target_book}:{self.target_element}",
            "call": self.call,
            "via": self.via,
        }


@dataclass(frozen=True)
class OpenCall:
    """One declared cross-book call or dependency that did not resolve."""

    kind: str
    source_book: str
    source_element: str
    call: str
    target: str
    reason: str
    host: str = ""
    path: str = ""
    router: str = ""
    route: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "source": f"{self.source_book}:{self.source_element}",
            "call": self.call,
            "target": self.target,
            "reason": self.reason,
            "host": self.host,
            "path": self.path,
        }


@dataclass(frozen=True)
class BookNode:
    """One loaded book inside a DependencyGraph."""

    module: str
    service: Service[Any]
    kind: str
    standalone: str = ""


@dataclass(frozen=True)
class DependencyGraph:
    """Immutable snapshot of loaded books, resolved cross-book edges and open calls."""

    seed: str
    books: dict[str, BookNode]
    edges: tuple[Edge, ...]
    open_calls: tuple[OpenCall, ...]
    links: tuple[Link, ...]
    skipped: dict[str, str]
    product_modules: frozenset[str]

    def services(self) -> Books:
        return {module: node.service for module, node in self.books.items()}

    def adjacency(self) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {module: set() for module in self.books}
        for edge in self.edges:
            if edge.source_book in graph and edge.target_book in graph and edge.source_book != edge.target_book:
                graph[edge.source_book].add(edge.target_book)
                graph[edge.target_book].add(edge.source_book)
        return graph

    def product_components(self) -> list[list[str]]:
        active = sorted(
            m for m in self.product_modules
            if m in self.books and self.books[m].kind == "product" and not self.books[m].standalone
        )
        if not active:
            return []
        adj = self.adjacency()
        visited: set[str] = set()
        components: list[list[str]] = []
        active_set = set(active)
        for start in active:
            if start in visited:
                continue
            comp: list[str] = []
            queue: deque[str] = deque([start])
            seen_walk: set[str] = {start}
            while queue:
                curr = queue.popleft()
                if curr in active_set:
                    visited.add(curr)
                    comp.append(curr)
                for nxt in adj.get(curr, ()):
                    if nxt not in seen_walk:
                        seen_walk.add(nxt)
                        queue.append(nxt)
            components.append(sorted(comp))
        components.sort(key=lambda c: (-len(c), c[0]))
        return components

    def disconnected_product_books(self) -> list[str]:
        comps = self.product_components()
        if len(comps) <= 1:
            return []
        if len(comps[0]) > 1:
            return sorted(m for comp in comps[1:] for m in comp)
        return sorted(m for comp in comps for m in comp)

    def unreferenced_local_third_party(self) -> list[str]:
        active_product = [
            m for m in self.product_modules
            if m in self.books and self.books[m].kind == "product" and not self.books[m].standalone
        ]
        if not active_product:
            return []
        referenced = {e.target_book for e in self.edges} | {e.source_book for e in self.edges}
        return sorted(
            m for m in self.product_modules
            if m in self.books and self.books[m].kind == "third_party" and not self.books[m].standalone and m not in referenced
        )


class BookSource(Protocol):
    """Port for discovering book modules to include in a DependencyGraph."""

    def discover(self, seed: str, service: Service[Any], root: str | None) -> list[str]:
        ...


def is_third_party_module(module: str) -> bool:
    return module.startswith(THIRD_PARTY_PREFIX)


def book_kind(module: str, service: Service[Any]) -> str:
    return "third_party" if (getattr(service, "documentation", None) is not None or is_third_party_module(module)) else "product"


def _same_product_modules(module: str, every: list[str]) -> list[str]:
    if is_third_party_module(module):
        return [module]
    parts = module.split(".")
    if len(parts) >= 3:
        prefix = ".".join(parts[:2]) + "."
        return [name for name in every if name.startswith(prefix)]
    return [name for name in every if name.count(".") == 1]


class ProductBookSource:
    """Loads all books belonging to the same product scope as the seed."""

    def discover(self, seed: str, service: Service[Any], root: str | None) -> list[str]:
        if root is None:
            return [seed]
        every = services_of(root)
        names = _same_product_modules(seed, every)
        if seed not in names:
            names.insert(0, seed)
        return names


def _folder_mentions(folder: Path, needle: str) -> bool:
    if not folder.is_dir():
        return False
    pattern = re.compile(re.escape(needle) + r"(?![\w.-])")
    for path in folder.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        try:
            if pattern.search(path.read_text(encoding="utf-8", errors="ignore")):
                return True
        except OSError:
            continue
    return False


def direct_book_refs(module: str, service: Service[Any]) -> list[str]:
    from ostler.book.check import references

    refs: list[str] = []
    for dep in getattr(service, "dependencies", ()):
        target = getattr(dep, "book", "")
        if isinstance(target, str) and target and target not in refs:
            refs.append(target)
    if hasattr(service, "journeys") and hasattr(service, "matrices"):
        for ref in references(module, service):
            if ref.owner and ref.owner not in refs:
                refs.append(ref.owner)
    for screen in getattr(service, "screens", ()):
        if not hasattr(screen, "attributes"):
            continue
        for _, comp in screen.attributes():
            if comp.lists is not None and isinstance(comp.lists.given, Asked):
                owner = comp.lists.given.book
                if owner and owner not in refs:
                    refs.append(owner)
    return refs


class ReferencedBookSource:
    """Loads books explicitly named via `book=`, `Foreign.owner` or `Asked`, and reverse-scans other products for books that name the seed."""

    def __init__(self, reverse: bool = True) -> None:
        self.reverse = reverse

    def discover(self, seed: str, service: Service[Any], root: str | None) -> list[str]:
        found = list(direct_book_refs(seed, service))
        if not self.reverse or root is None:
            return found
        every = services_of(root)
        own = set(_same_product_modules(seed, every)) | {seed}
        for candidate in every:
            if candidate in own or is_third_party_module(candidate):
                continue
            folder = Path(root).joinpath(*candidate.split("."))
            if _folder_mentions(folder, seed):
                for sibling in _same_product_modules(candidate, every):
                    if sibling not in found:
                        found.append(sibling)
        return found


def page_host(service: Service[Any]) -> str | None:
    surface = getattr(service, "surface", None)
    return surface.host if isinstance(surface, type) and issubclass(surface, PageSurface) else None


def mobile_hosts(service: Service[Any]) -> tuple[str, ...]:
    surface = getattr(service, "surface", None)
    if isinstance(surface, type) and issubclass(surface, MobileSurface) and surface.listens:
        return tuple(dict.fromkeys(surface.listens.values()))
    return ()


def default_hosts(service: Service[Any]) -> tuple[str, ...]:
    """The hosts an endpoint that names no host answers at: the host named after the service, else the hosts of the
    default environment that no page of the service serves."""
    environments = getattr(service, "environments", {})
    default_env = getattr(service, "default_environment", "")
    environment = environments.get(default_env) or next(iter(environments.values()), None)
    hosts = tuple(environment.hosts) if environment is not None else ()
    name = getattr(service, "name", "")
    if name in hosts:
        return (name,)
    if len(hosts) == 1:
        return hosts
    return tuple(host for host in hosts if host != page_host(service))


def is_http_endpoint(endpoint: type[Endpoint]) -> bool:
    return not issubclass(endpoint, (Command, Rpc))


def is_command(endpoint: type[Endpoint]) -> TypeGuard[type[Command]]:
    return issubclass(endpoint, Command)


def is_rpc(endpoint: type[Endpoint]) -> TypeGuard[type[Rpc]]:
    return issubclass(endpoint, Rpc)


def _segments(path: str) -> list[str]:
    return [part for part in path.split("/") if part]


def _seg_matches(asked_seg: str, declared_seg: str) -> bool:
    return asked_seg == declared_seg or PARAMETER.fullmatch(declared_seg) is not None


def path_specificity(asked: str, declared: str) -> int:
    """Count literal segments in `asked` matched literally in `declared`."""
    wanted, held = _segments(asked), _segments(declared)
    return sum(1 for a, b in zip(wanted, held) if a == b and PARAMETER.fullmatch(b) is None)


def answers_path(asked: str, declared: str, *, exact: bool = False) -> bool:
    """Whether an endpoint at `declared` answers a request at `asked`."""
    if asked.endswith("/**") or asked == "**":
        base = asked.removesuffix("/**") if asked.endswith("/**") else ""
        wanted, held = _segments(base), _segments(declared)
        return len(wanted) <= len(held) and all(_seg_matches(a, b) for a, b in zip(wanted, held))
    wanted, held = _segments(asked), _segments(declared)
    if exact:
        return len(wanted) == len(held) and all(_seg_matches(a, b) for a, b in zip(wanted, held))
    if len(wanted) > len(held):
        return False
    if not all(_seg_matches(a, b) for a, b in zip(wanted, held)):
        return False
    if len(wanted) == len(held):
        return True
    if any(not PARAMETER.fullmatch(a) and PARAMETER.fullmatch(b) for a, b in zip(wanted, held)):
        return False
    return all(PARAMETER.fullmatch(seg) is not None for seg in held[len(wanted):])


def command_literal_words(cmd: type[Command]) -> tuple[str, ...]:
    return tuple(t for t in cmd.argv if isinstance(t, str))


def command_subcommand_words(cmd: type[Command]) -> tuple[str, ...]:
    return tuple(t for t in cmd.argv if isinstance(t, str) and not t.startswith("-"))


def answers_command(invoke: Invoke, cmd: type[Command]) -> bool:
    if cmd.program != invoke.service.program:
        return False
    return command_literal_words(cmd) == invoke.words or command_subcommand_words(cmd) == invoke.words
