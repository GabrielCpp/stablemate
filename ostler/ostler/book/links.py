"""Cross-book system view, link resolution facade, explain hooks, and `ostler book system` CLI.

Delegates graph assembly to `systemgraph`, verification to `systemcheck`,
QA surface traversal to `impact`, and upgrade auditing to `audit`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ostler.book.audit import build_upgrade_plan, format_upgrade_plan
from ostler.book.errors import BookError
from ostler.book.eventmap import Books
from ostler.book.http import Endpoint
from ostler.book.impact import compute_impact, format_impact
from ostler.book.listed import unwritten_findings
from ostler.book.platform import Resource
from ostler.book.routing import Router
from ostler.book.screen import Screen
from ostler.book.service import Service
from ostler.book.systemcheck import DECLARED, GraphVerifier
from ostler.book.systemgraph import (
    PARAMETER,
    Ask,
    DependencyGraph,
    Edge,
    Link,
    answers_path,
    asks,
    assemble,
    default_hosts,
    endpoint_hosts,
    endpoints_at,
    mobile_hosts,
    page_host,
    page_hosts,
    resolve_ask,
    routers_of,
)

__all__ = [
    "Ask",
    "DECLARED",
    "Link",
    "PARAMETER",
    "add_parser",
    "answers_path",
    "asks",
    "cmd_system",
    "default_hosts",
    "endpoint_hosts",
    "endpoints_at",
    "explain_action",
    "explain_endpoint",
    "explain_screen",
    "link_faults",
    "links",
    "page_host",
    "page_hosts",
    "resolve",
    "routers_of",
    "system",
]

resolve = resolve_ask


def links(found: Books) -> list[Link]:
    """Every ask of every book of `found`, resolved."""
    routers = routers_of(found)
    out: list[Link] = []
    for module, service in found.items():
        start = page_host(service)
        calls = dict(getattr(service.surface, "calls", {}))
        listened = mobile_hosts(service)
        for ask in asks(module, service):
            if issubclass(ask.asker, Resource):
                if ask.asker.to:
                    out.append(resolve_ask(found, ask, ask.asker.to, {}, routers))
            elif start is not None:
                out.append(resolve_ask(found, ask, start, calls, routers, listened))
    return out


def address(module: str, cls: type) -> str:
    return f"{module}:{cls.__name__}"


def through(link: Link) -> str:
    if link.router is None or link.route is None:
        return ""
    return f" through {address(link.router_in, link.router)} {link.route.path}"


def reaches(link: Link, unplaced: str = "") -> str:
    """What an ask goes to, as `METHOD /path -> module:Endpoint through module:Router /route`, or the host when no endpoint answers."""
    text = f"{link.ask.method} {link.ask.path} -> "
    if link.answers:
        return text + ", ".join(address(module, endpoint) for module, endpoint in link.answers) + through(link)
    return text + f"host {link.host}{unplaced}"


def _asking(link: Link) -> str:
    return address(link.ask.module, link.ask.asker)


def link_faults(service: Service[Any], module: str) -> list[Any]:
    """Graph integrity, completeness, connectivity and external-book findings for `module`."""
    graph = assemble(module, service)
    return GraphVerifier().verify(graph, scope=module)


def book_notes(found_in: dict[str, str]) -> list[str]:
    return [f"{name} cannot be loaded: {why}" for name, why in found_in.items()]


def _format_edge(edge: Edge) -> str:
    via = f" through {edge.via}" if edge.via else ""
    return f"{edge.kind} {edge.source_book}:{edge.source_element} {edge.call} -> {edge.target_book}:{edge.target_element}{via}"


def explain_screen(module: str, service: Service[Any], screen: type[Screen]) -> None:
    graph = assemble(module, service)
    for line in book_notes(graph.skipped):
        print(line)
    mine = [link for link in graph.links if link.ask.module == module and link.ask.asker is screen]
    if mine:
        print("asks:")
        for link in mine:
            print(f"    {reaches(link, ' (no book)')}")
    other = [
        e for e in graph.edges
        if e.source_book == module and e.source_element == screen.__name__ and e.kind != "http"
    ]
    if other:
        print("calls:")
        for e in other:
            print(f"    {e.kind} {e.call} -> {e.target_book}:{e.target_element}")


def explain_endpoint(module: str, service: Service[Any], endpoint: type[Endpoint]) -> None:
    graph = assemble(module, service)
    for line in book_notes(graph.skipped):
        print(line)
    askers = list(dict.fromkeys(_asking(link) for link in graph.links if (module, endpoint) in link.answers))
    if askers:
        print("asked by:")
        for asker in askers:
            print(f"    {asker}")
    direct_callers = list(dict.fromkeys(
        f"{e.source_book}:{e.source_element} ({e.kind} {e.call})"
        for e in graph.edges
        if e.target_book == module and e.target_element == endpoint.__name__
        and f"{e.source_book}:{e.source_element}" not in askers
    ))
    if direct_callers:
        print("called by:")
        for caller in direct_callers:
            print(f"    {caller}")
    carried = getattr(endpoint, "carries", None)
    names = {endpoint.__name__} | ({carried.__name__} if carried is not None else set())
    outgoing = [e for e in graph.edges if e.source_book == module and e.source_element in names]
    if outgoing:
        print("calls:")
        for e in outgoing:
            print(f"    {e.kind} {e.call} -> {e.target_book}:{e.target_element}")


def explain_action(module: str, service: Service[Any], action: type) -> None:
    graph = assemble(module, service)
    outgoing = [e for e in graph.edges if e.source_book == module and e.source_element == action.__name__]
    if outgoing:
        print("calls:")
        for e in outgoing:
            print(f"    {e.kind} {e.call} -> {e.target_book}:{e.target_element}")


def system(module: str, service: Service[Any]) -> tuple[list[tuple[str, type[Router]]], list[Link], list[Link], dict[str, str]]:
    graph = assemble(module, service)
    found = graph.services()
    return (
        [pair for held in routers_of(found).values() for pair in held],
        [link for link in graph.links if link.answers],
        [link for link in graph.links if not link.answers],
        graph.skipped,
    )


def _link_fields(link: Link) -> dict[str, Any]:
    return {
        "asker": _asking(link),
        "method": link.ask.method,
        "path": link.ask.path,
        "host": link.host,
        "resolved": link.path,
        "answers": [address(module, endpoint) for module, endpoint in link.answers],
        "router": address(link.router_in, link.router) if link.router is not None else None,
        "route": link.route.path if link.route is not None else None,
    }


def _system_json(graph: DependencyGraph) -> dict[str, Any]:
    from ostler.book import platformread

    found = graph.services()
    routers = [pair for held in routers_of(found).values() for pair in held]
    placed = [link for link in graph.links if link.answers]
    unplaced = [link for link in graph.links if not link.answers]
    disconnected = graph.disconnected_product_books()
    disconnected_set = set(disconnected) | set(graph.unreferenced_local_third_party())
    return {
        "routers": [
            {
                "router": address(module, router),
                "host": router.host,
                "routes": [{"path": r.path, "to": r.to, "drops": r.drops} for r in router.routes],
            }
            for module, router in routers
        ],
        "runtimes": platformread.runtime_fields(found),
        "resources": platformread.resource_fields(found),
        "links": [_link_fields(link) for link in placed],
        "open": [{"asker": _asking(link), "method": link.ask.method, "path": link.ask.path, "host": link.host} for link in unplaced],
        "edges": [edge.as_dict() for edge in graph.edges],
        "books": [
            {
                "module": node.module,
                "kind": node.kind,
                "standalone": node.standalone,
                "connected": node.module not in disconnected_set,
            }
            for node in graph.books.values()
        ],
        "disconnected": sorted(disconnected_set),
    }


def cmd_system(service: Service[Any], args: argparse.Namespace) -> int:
    from ostler.book import platformread

    graph = assemble(args.service, service)
    for line in book_notes(graph.skipped):
        print(line, file=sys.stderr)
    if getattr(args, "impact", None) is not None:
        raw_elements = [part.strip() for item in args.impact for part in item.split(",") if part.strip()]
        try:
            report = compute_impact(graph, args.service, tuple(raw_elements))
        except BookError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(report.as_dict(), indent=2))
            return 0
        for line in format_impact(report):
            print(line)
        return 0
    if getattr(args, "audit", False):
        plan = build_upgrade_plan(graph, getattr(args, "app", None))
        if args.json:
            print(json.dumps(plan.as_dict(), indent=2))
            return 0
        for line in format_upgrade_plan(plan):
            print(line)
        return 0
    if getattr(args, "check", False):
        findings = [*GraphVerifier().verify(graph, scope=None), *unwritten_findings(Path(getattr(args, "app", None) or Path.cwd()), told=False)]
        if args.json:
            print(json.dumps({
                "ok": not any(not f.told for f in findings),
                "findings": [{"name": f.name, "problem": f.problem, "blocks": f.blocks, "told": f.told} for f in findings],
            }, indent=2))
            return 1 if any(not f.told for f in findings) else 0
        for finding in findings:
            print(f"{'NOTE ' if finding.told else 'CHECK'}  {finding}")
        failing = sum(not f.told for f in findings)
        if failing:
            print(f"system check: {failing} finding{'s' if failing != 1 else ''}")
            return 1
        print("system check: ok")
        return 0
    if args.json:
        print(json.dumps(_system_json(graph), indent=2))
        return 0
    found = graph.services()
    routers = [pair for held in routers_of(found).values() for pair in held]
    placed = [link for link in graph.links if link.answers]
    unplaced = [link for link in graph.links if not link.answers]
    for module, router in routers:
        print(f"router {address(module, router)} at {router.host}")
        for route in router.routes:
            print(f"  {route.line()}")
    for line in platformread.lines(found):
        print(line)
    for link in placed:
        print(f"link {_asking(link)} {reaches(link)}")
    link_pairs = {(link.ask.module, link.ask.asker.__name__, f"{link.ask.method} {link.ask.path}") for link in placed}
    for edge in graph.edges:
        if edge.kind == "runtime":
            continue
        if edge.kind == "http" and (edge.source_book, edge.source_element, edge.call) in link_pairs:
            continue
        print(_format_edge(edge))
    for link in unplaced:
        print(f"open {_asking(link)} {reaches(link)}")
    unplaced_pairs = {(link.ask.module, link.ask.asker.__name__, f"{link.ask.method} {link.ask.path}") for link in unplaced}
    for item in graph.open_calls:
        if item.kind == "http" and (item.source_book, item.source_element, item.call) in unplaced_pairs:
            continue
        print(f"open {item.source_book}:{item.source_element} {item.kind} {item.call} -> {item.target} ({item.reason})")
    for module in sorted(set(graph.disconnected_product_books()) | set(graph.unreferenced_local_third_party())):
        print(f"disconnected {module}")
    return 0


def add_parser(sub: Any) -> None:
    parser = sub.add_parser("system", help="print or check the product's cross-book dependency graph, QA impact, or upgrade audit")
    parser.add_argument("service")
    parser.add_argument("--json", action="store_true", help="print output as JSON")
    parser.add_argument("--check", action="store_true", help="verify link integrity, completeness, and graph connectivity across the product")
    parser.add_argument("--impact", nargs="*", metavar="ELEMENT", default=None, help="compute upstream and downstream QA surface for the given elements (or whole book when omitted)")
    parser.add_argument("--audit", action="store_true", help="audit existing books and optional source code to produce an upgrade checklist")
    parser.add_argument("--app", default=None, help="code repository root to scan when running --audit")
