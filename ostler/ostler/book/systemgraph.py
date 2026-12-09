"""Unified cross-book dependency graph assembly.

Loads product books and referenced third-party or cross-repo books offline,
indexes callable operations (HTTP endpoints, gRPC RPCs, CLI commands, flags,
events, runtimes), and resolves every cross-book declaration into one immutable
`DependencyGraph` shared by verification, system views, QA impact analysis, and
upgrade auditing."""

from __future__ import annotations

from collections import deque
from typing import Any

from ostler.book.dependencies import Invoke, Request, RpcCall
from ostler.book.eventmap import Books, load_service, root_of
from ostler.book.graphmodel import (
    Ask,
    BookNode,
    BookSource,
    DependencyGraph,
    Edge,
    Link,
    OpenCall,
    PARAMETER,
    ProductBookSource,
    ReferencedBookSource,
    answers_command,
    answers_path,
    book_kind,
    command_literal_words,
    command_subcommand_words,
    default_hosts,
    direct_book_refs,
    is_command,
    is_http_endpoint,
    is_rpc,
    is_third_party_module,
    mobile_hosts,
    page_host,
)
from ostler.book.graphresolve import (
    asks,
    call_holders,
    endpoint_hosts,
    endpoints_at,
    page_hosts,
    resolve_ask,
    resolve_existing_links,
    resolve_flags,
    resolve_http_call,
    resolve_invoke,
    resolve_rpc_call,
    resolve_unlinked_dependencies,
    routers_of,
    rpcs_at,
)
from ostler.book.platform import Resource
from ostler.book.screen import Screen
from ostler.book.service import Service

__all__ = [
    "Ask",
    "BookNode",
    "BookSource",
    "DependencyGraph",
    "Edge",
    "Link",
    "OpenCall",
    "PARAMETER",
    "ProductBookSource",
    "ReferencedBookSource",
    "answers_command",
    "answers_path",
    "asks",
    "assemble",
    "book_kind",
    "command_literal_words",
    "command_subcommand_words",
    "default_hosts",
    "endpoint_hosts",
    "endpoints_at",
    "is_command",
    "is_http_endpoint",
    "is_rpc",
    "is_third_party_module",
    "mobile_hosts",
    "page_host",
    "page_hosts",
    "resolve_ask",
    "routers_of",
    "rpcs_at",
]


def assemble(
    seed: str,
    service: Service[Any],
    *,
    sources: tuple[BookSource, ...] | None = None,
    loaded: Books | None = None,
) -> DependencyGraph:
    """Build the complete immutable DependencyGraph starting from `seed`."""
    found: Books = dict(loaded) if loaded is not None else {seed: service}
    found.setdefault(seed, service)
    skipped: dict[str, str] = {}
    root = root_of(seed)
    product_modules: set[str] = set()
    if loaded is None:
        active_sources = sources if sources is not None else (ProductBookSource(), ReferencedBookSource())
        product_source = active_sources[0]
        for name in product_source.discover(seed, service, root):
            product_modules.add(name)
        queue: deque[str] = deque()
        queued: set[str] = {seed}
        for source in active_sources:
            for name in source.discover(seed, service, root):
                if name not in queued:
                    queued.add(name)
                    queue.append(name)
        while queue:
            name = queue.popleft()
            if name in found or name in skipped:
                continue
            loaded_svc, err = load_service(name)
            if loaded_svc is None:
                skipped[name] = err
                continue
            found[name] = loaded_svc
            for ref in direct_book_refs(name, loaded_svc):
                if ref not in queued:
                    queued.add(ref)
                    queue.append(ref)
    else:
        product_modules = {m for m in found if not is_third_party_module(m)}
    routers = routers_of(found)
    resolved_links: list[Link] = []
    edges: list[Edge] = []
    open_calls: list[OpenCall] = []
    seen_edges: set[Edge] = set()
    seen_opens: set[OpenCall] = set()

    def add_edge(edge: Edge) -> None:
        if edge not in seen_edges:
            seen_edges.add(edge)
            edges.append(edge)

    def add_open(item: OpenCall) -> None:
        if item not in seen_opens:
            seen_opens.add(item)
            open_calls.append(item)

    held_hosts = endpoint_hosts(found)
    p_hosts = page_hosts(found)
    for module, svc in found.items():
        start = page_host(svc)
        calls_map = dict(getattr(getattr(svc, "surface", None), "calls", {}))
        listened = mobile_hosts(svc)
        for ask in asks(module, svc):
            if issubclass(ask.asker, Resource):
                if not ask.asker.to:
                    continue
                link = resolve_ask(found, ask, ask.asker.to, {}, routers)
            elif start is not None:
                link = resolve_ask(found, ask, start, calls_map, routers, listened)
            else:
                continue
            resolved_links.append(link)
            via = f"{link.router_in}:{link.router.__name__} {link.route.path}" if link.router and link.route else ""
            if link.answers:
                for target_mod, endpoint in link.answers:
                    add_edge(Edge("http", module, ask.asker.__name__, target_mod, endpoint.__name__, f"{ask.method} {ask.path}", via))
            else:
                if link.host in held_hosts:
                    reason = "no_operation"
                elif link.router is None and link.host == start and issubclass(ask.asker, Screen):
                    reason = "unrouted_own_host"
                elif link.host not in p_hosts:
                    reason = "unknown_host"
                else:
                    reason = "unrouted_own_host"
                add_open(OpenCall(
                    "http",
                    module,
                    ask.asker.__name__,
                    f"{ask.method} {ask.path}",
                    link.host,
                    reason,
                    host=link.host,
                    path=link.path,
                    router=f"{link.router_in}:{link.router.__name__}" if link.router else "",
                    route=link.route.path if link.route else "",
                ))
        for element_name, declared_calls in call_holders(module, svc):
            for call in declared_calls:
                if isinstance(call, Request):
                    new_edges, new_opens = resolve_http_call(module, element_name, call, found, skipped)
                elif isinstance(call, RpcCall):
                    new_edges, new_opens = resolve_rpc_call(module, element_name, call, found, skipped)
                elif isinstance(call, Invoke):
                    new_edges, new_opens = resolve_invoke(module, element_name, call, found, skipped)
                else:
                    continue
                for e in new_edges:
                    add_edge(e)
                for o in new_opens:
                    add_open(o)
        flag_edges, flag_opens = resolve_flags(module, svc, found, skipped)
        for e in flag_edges:
            add_edge(e)
        for o in flag_opens:
            add_open(o)
        for e in resolve_existing_links(module, svc, found):
            add_edge(e)
        for o in resolve_unlinked_dependencies(module, svc, found, skipped):
            add_open(o)
    nodes = {
        module: BookNode(module, svc, book_kind(module, svc), getattr(svc, "standalone", ""))
        for module, svc in found.items()
    }
    return DependencyGraph(
        seed=seed,
        books=nodes,
        edges=tuple(edges),
        open_calls=tuple(open_calls),
        links=tuple(resolved_links),
        skipped=skipped,
        product_modules=frozenset(product_modules),
    )
