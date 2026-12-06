"""Verification rules over a cross-book DependencyGraph.

Every rule implements the `GraphRule` protocol and emits blocking `Finding`s
so both `ostler book check <book>` and `ostler book system <book> --check`
enforce referential integrity, kind compatibility, complete link declarations,
and product graph connectivity."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from ostler.book.platform import Resource
from ostler.book.routing import Router
from ostler.book.screen import Screen
from ostler.book.systemgraph import (
    DependencyGraph,
    OpenCall,
    asks,
    endpoint_hosts,
    page_host,
    page_hosts,
    routers_of,
)

if TYPE_CHECKING:
    from ostler.book.check import Finding

DECLARED = "declare the endpoint in that host's book or correct the request"


class GraphRule(Protocol):
    """Port for one structural invariant evaluated over a DependencyGraph."""

    def evaluate(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        ...


def _in_scope(module: str, scope: str | None) -> bool:
    return scope is None or module == scope


def _source_label(item: OpenCall, graph: DependencyGraph) -> str:
    node = graph.books.get(item.source_book)
    if node is not None:
        if any(s.__name__ == item.source_element for s in node.service.screens):
            return f"screen {item.source_element}"
        if any(r.__name__ == item.source_element for r in node.service.resources):
            return f"resource {item.source_element}"
    if item.source_element.startswith(("dependency ", "flag ")):
        return item.source_element
    return f"{item.source_book}:{item.source_element}" if item.source_book != graph.seed else item.source_element


class LinkIntegrityRule:
    """Fails declared links targeting missing books, missing operations, kind mismatches, or invalid routers."""

    def evaluate(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        from ostler.book.check import Finding, unregistered

        found_services = graph.services()
        held = endpoint_hosts(found_services)
        pages = page_hosts(found_services)
        routers = routers_of(found_services)
        known = held | pages | set(routers) | {
            runtime.host for loaded in found_services.values() for runtime in loaded.runtimes
        }
        out: list[Finding] = []
        seen: set[Finding] = set()

        def emit(finding: Finding) -> None:
            if finding not in seen:
                seen.add(finding)
                out.append(finding)

        if scope is None:
            for name, err in sorted(graph.skipped.items()):
                emit(Finding(f"book {name}", f"could not be loaded: {err}"))
        for module, node in graph.books.items():
            if not _in_scope(module, scope):
                continue
            for f in unregistered(module, Router, node.service.routers, "service.routers"):
                emit(f)
            for router in node.service.routers:
                for route in router.routes:
                    if route.to not in known:
                        suffix = f" (not read: {', '.join(graph.skipped)})" if graph.skipped else ""
                        emit(Finding(
                            f"router {router.__name__}",
                            f"route `{route.path}` goes to `{route.to}`, which is no endpoint host, page host or router "
                            f"host of any loaded book: declare the host's book or correct the route{suffix}",
                            blocks=not graph.skipped,
                            told=bool(graph.skipped),
                        ))
        for host, claimed in routers.items():
            if len(claimed) > 1 and (scope is None or any(owner == scope for owner, _ in claimed)):
                names = " and ".join(f"{owner}:{router.__name__}" for owner, router in claimed)
                emit(Finding(f"router host {host}", f"{names} both claim host `{host}`: keep one router for it"))

        for link in graph.links:
            if not _in_scope(link.ask.module, scope):
                continue
            if link.host in held and not link.answers:
                kind_word = "resource" if issubclass(link.ask.asker, Resource) else "screen"
                how = f", which goes to `{link.host}`" + (
                    f" through {link.router.__name__} `{link.route.path}`" if link.router and link.route else ""
                )
                problem = (
                    f"asks `{link.ask.method} {link.ask.path}`{how}, and no endpoint at `{link.host}` answers "
                    f"`{link.ask.method} {link.path}`: {DECLARED}"
                )
                emit(Finding(f"{kind_word} {link.ask.asker.__name__}", problem))

        for item in graph.open_calls:
            if not _in_scope(item.source_book, scope):
                continue
            if item.source_element in {link.ask.asker.__name__ for link in graph.links if link.ask.module == item.source_book} and item.reason == "no_operation":
                continue
            label = _source_label(item, graph)
            if item.reason == "missing_book":
                detail = f" ({item.host})" if item.host else ""
                emit(Finding(label, f"links `{item.call}` to `{item.target}`, which cannot be loaded{detail}: author that book or fix the `book=` module"))
            elif item.reason == "kind_mismatch":
                emit(Finding(label, f"links `{item.call}` as `{item.kind}` to `{item.target}`, whose operations are a different kind: use the matching call type"))
            elif item.reason == "no_operation":
                emit(Finding(label, f"calls `{item.call}` on `{item.target}`, and no matching `{item.kind}` operation exists there: declare it in `{item.target}` or fix the call"))
        return out


class GraphCompletenessRule:
    """Fails open calls, unlinked dependencies, and screens that declare neither `sends` nor `sends_none`."""

    def evaluate(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        from ostler.book.check import Finding

        found_services = graph.services()
        held = endpoint_hosts(found_services)
        pages = page_hosts(found_services)
        out: list[Finding] = []
        seen: set[Finding] = set()

        def emit(finding: Finding) -> None:
            if finding not in seen:
                seen.add(finding)
                out.append(finding)

        for module, node in graph.books.items():
            if not _in_scope(module, scope):
                continue
            mine_links = [link for link in graph.links if link.ask.module == module]
            open_hosts = sorted({link.host for link in mine_links if link.host not in held and link.host not in pages})
            if open_hosts:
                count = sum(link.host in open_hosts for link in mine_links)
                names = ", ".join(f"`{host}`" for host in open_hosts)
                emit(Finding(
                    f"book {module}",
                    f"{count} ask{'s' if count != 1 else ''} go to {'a host' if len(open_hosts) == 1 else 'hosts'} no endpoint "
                    f"or page of any loaded book has: {names}. State `calls` on the surface or a Router at that host",
                    blocks=False,
                ))
            own = page_host(node.service)
            staying = [
                link for link in mine_links
                if link.router is None and link.host == own and not link.answers and issubclass(link.ask.asker, Screen)
            ]
            if own is not None and staying:
                count = len(staying)
                emit(Finding(
                    f"book {module}",
                    f"{count} ask{' stays' if count == 1 else 's stay'} at the page's own host {own}, where no endpoint answers: "
                    "state a Router at that host or calls on the surface",
                    blocks=False,
                ))
            if own is not None:
                asking = {ask.asker for ask in asks(module, node.service)}
                for screen in node.service.screens:
                    if not screen.sends and not screen.sends_none and screen not in asking:
                        emit(Finding(
                            f"screen {screen.__name__}",
                            "states no request: state in `sends` each request the page sends, or set `sends_none = '<reason>'` when it sends none",
                            blocks=False,
                        ))
            for item in graph.open_calls:
                if item.source_book != module:
                    continue
                if item.reason == "unknown_host" and item.source_element not in {link.ask.asker.__name__ for link in mine_links}:
                    label = _source_label(item, graph)
                    emit(Finding(
                        label,
                        f"calls `{item.call}` targeting `{item.target}`, which no loaded book serves: add its book or set `book=` on the dependency",
                        blocks=False,
                    ))
                elif item.reason == "unlinked_dependency":
                    label = _source_label(item, graph)
                    emit(Finding(
                        label,
                        f"{item.call} targets `{item.target}`, which no loaded book serves: declare its book or set `book=` on the dependency",
                        blocks=False,
                    ))
        return out


class GraphConnectivityRule:
    """Fails non-standalone product books disconnected from the product graph and unreferenced product-local third-party books."""

    def evaluate(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        from ostler.book.check import Finding

        out: list[Finding] = []
        disconnected = graph.disconnected_product_books()
        for module in disconnected:
            if not _in_scope(module, scope):
                continue
            out.append(Finding(
                f"book {module}",
                "is disconnected from the product graph: add cross-book API, command, or flag links, or set `standalone = '<reason>'` on Service",
                blocks=False,
            ))
        for module in graph.unreferenced_local_third_party():
            if not _in_scope(module, scope):
                continue
            out.append(Finding(
                f"book {module}",
                "is a third-party book with no caller in this product: link calling books to it or set `standalone = '<reason>'` on Service",
                blocks=False,
            ))
        return out


class ExternalBookRule:
    """Ensures third-party books under `services.third_party.` declare `Documentation` and no `app`."""

    def evaluate(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        from ostler.book.check import Finding

        out: list[Finding] = []
        for module, node in graph.books.items():
            if not _in_scope(module, scope):
                continue
            if node.kind == "third_party" and node.service.documentation is None:
                out.append(Finding(
                    f"book {module}",
                    "lives under `services.third_party.` and declares no `documentation`: set `documentation=Documentation(sites=(...))`",
                ))
        return out


DEFAULT_RULES: tuple[GraphRule, ...] = (
    LinkIntegrityRule(),
    GraphCompletenessRule(),
    GraphConnectivityRule(),
    ExternalBookRule(),
)


class GraphVerifier:
    """Runs the configured GraphRules over a DependencyGraph."""

    def __init__(self, rules: tuple[GraphRule, ...] = DEFAULT_RULES) -> None:
        self.rules = rules

    def verify(self, graph: DependencyGraph, *, scope: str | None = None) -> list[Finding]:
        findings: list[Finding] = []
        seen: set[Finding] = set()
        for rule in self.rules:
            for item in rule.evaluate(graph, scope=scope):
                if item not in seen:
                    seen.add(item)
                    findings.append(item)
        return findings
