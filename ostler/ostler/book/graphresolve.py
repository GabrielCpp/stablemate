"""Edge and open-call resolution helpers over a loaded set of service books."""

from __future__ import annotations

from typing import Any, Iterator

from ostler.book.asked import Asked
from ostler.book.dependencies import CliService, Flag, HttpService, Invoke, Request, RpcCall
from ostler.book.eventmap import Books
from ostler.book.graphmodel import (
    Ask,
    Edge,
    Link,
    OpenCall,
    answers_command,
    answers_path,
    default_hosts,
    is_command,
    is_http_endpoint,
    is_rpc,
    page_host,
    path_specificity,
)
from ostler.book.http import Endpoint
from ostler.book.routing import Router
from ostler.book.rpc import Rpc
from ostler.book.search import actions_of
from ostler.book.service import Service


def asks(module: str, service: Service[Any]) -> Iterator[Ask]:
    for resource in getattr(service, "resources", ()):
        for wanted in resource.sends:
            method, path = getattr(wanted, "method", None), getattr(wanted, "path", None)
            if isinstance(method, str) and isinstance(path, str):
                yield Ask(module, resource, method, path, getattr(wanted, "text", f"{method} {path}"))
    for screen in getattr(service, "screens", ()) if page_host(service) is not None else ():
        given = (component.lists.given for _, component in screen.attributes() if component.lists is not None)
        seen: dict[tuple[str, str], Ask] = {}
        for wanted in (*screen.sends, *given):
            method, path = getattr(wanted, "method", None), getattr(wanted, "path", None)
            if isinstance(method, str) and isinstance(path, str):
                seen.setdefault((method, path), Ask(module, screen, method, path, getattr(wanted, "text", f"{method} {path}")))
        yield from seen.values()


def routers_of(found: Books) -> dict[str, list[tuple[str, type[Router]]]]:
    table: dict[str, list[tuple[str, type[Router]]]] = {}
    for module, service in found.items():
        for router in getattr(service, "routers", ()):
            table.setdefault(router.host, []).append((module, router))
    return table


def answering(endpoint: type[Endpoint] | type[Rpc], service: Service[Any]) -> tuple[str, ...]:
    return (endpoint.host,) if endpoint.host else default_hosts(service)


def endpoints_at(found: Books, host: str) -> list[tuple[str, type[Endpoint]]]:
    return [
        (module, endpoint)
        for module, service in found.items()
        for endpoint in getattr(service, "endpoints", ())
        if is_http_endpoint(endpoint) and host in answering(endpoint, service)
    ]


def rpcs_at(found: Books, host: str) -> list[tuple[str, type[Rpc]]]:
    return [
        (module, endpoint)
        for module, service in found.items()
        for endpoint in getattr(service, "endpoints", ())
        if is_rpc(endpoint) and host in answering(endpoint, service)
    ]


def endpoint_hosts(found: Books) -> set[str]:
    return {
        host
        for service in found.values()
        for endpoint in getattr(service, "endpoints", ())
        if is_http_endpoint(endpoint) or is_rpc(endpoint)
        for host in answering(endpoint, service)
    } - {""}


def page_hosts(found: Books) -> set[str]:
    return {host for service in found.values() if (host := page_host(service)) is not None}


def _prefix(path: str, calls: dict[str, str]) -> str | None:
    held = [key for key in calls if path == key.rstrip("/") or path.startswith(key.rstrip("/") + "/")]
    return max(held, key=lambda key: len(key.rstrip("/"))) if held else None


def _prefer_specific(asked_path: str, matches: list[tuple[str, type[Endpoint]]]) -> list[tuple[str, type[Endpoint]]]:
    if len(matches) <= 1 or asked_path.endswith("/**") or asked_path == "**":
        return matches
    best = max(path_specificity(asked_path, ep.path) for _, ep in matches)
    return [(m, ep) for m, ep in matches if path_specificity(asked_path, ep.path) == best]


def resolve_ask(
    found: Books,
    ask: Ask,
    start: str,
    calls: dict[str, str],
    routers: dict[str, list[tuple[str, type[Router]]]],
    listened: tuple[str, ...] = (),
) -> Link:
    host, path, router, route, router_in = start, ask.path, None, None, ""
    prefix = _prefix(ask.path, calls)
    if prefix is not None:
        host = calls[prefix]
    elif len(listened) == 1:
        host = listened[0]
    elif start in routers:
        router_in, held = routers[start][0]
        route = held.route_of(ask.path)
        if route is not None:
            router, host, path = held, route.to, route.dropped(ask.path)
    raw_answering = [
        (module, endpoint)
        for module, endpoint in endpoints_at(found, host)
        if endpoint.method == ask.method and answers_path(path, endpoint.path, exact=False)
    ]
    answering = tuple(_prefer_specific(path, raw_answering))
    return Link(ask, host, router, route, answering, path, router_in if router is not None else "")


def call_holders(module: str, service: Service[Any]) -> list[tuple[str, tuple[Any, ...]]]:
    holders: list[tuple[str, tuple[Any, ...]]] = []
    seen_actions: set[type] = set()
    for endpoint in getattr(service, "endpoints", ()):
        if endpoint.calls:
            holders.append((endpoint.__name__, tuple(endpoint.calls)))
    if hasattr(service, "endpoints") and hasattr(service, "interactions"):
        for action in actions_of(service, module):
            if action not in seen_actions and action.calls:
                seen_actions.add(action)
                holders.append((action.__name__, tuple(action.calls)))
    return holders


def resolve_http_call(
    source_book: str,
    source_element: str,
    req: Request,
    found: Books,
    skipped: dict[str, str],
) -> tuple[list[Edge], list[OpenCall]]:
    svc = req.service
    label = f"{req.method.upper()} {req.path}"
    if svc.book:
        if svc.book not in found:
            why = skipped.get(svc.book, "book not found")
            return [], [OpenCall("http", source_book, source_element, label, svc.book, "missing_book", path=req.path, host=why)]
        target_service = found[svc.book]
        http_eps = [ep for ep in target_service.endpoints if is_http_endpoint(ep)]
        matches = _prefer_specific(
            req.path,
            [(svc.book, ep) for ep in http_eps if ep.method == req.method.upper() and answers_path(req.path, ep.path, exact=True)],
        )
        if matches:
            return [Edge("http", source_book, source_element, m, ep.__name__, label) for m, ep in matches], []
        if not http_eps and any(is_command(ep) or is_rpc(ep) for ep in target_service.endpoints):
            return [], [OpenCall("http", source_book, source_element, label, svc.book, "kind_mismatch", path=req.path)]
        return [], [OpenCall("http", source_book, source_element, label, svc.book, "no_operation", path=req.path)]
    target_host = svc.host or svc.name
    candidates = endpoints_at(found, target_host)
    if not candidates and outside_vendor(svc):
        return [], []
    if not candidates:
        return [], [OpenCall("http", source_book, source_element, label, target_host, "unknown_host", host=target_host, path=req.path)]
    matches = _prefer_specific(
        req.path,
        [(m, ep) for m, ep in candidates if ep.method == req.method.upper() and answers_path(req.path, ep.path, exact=True)],
    )
    if matches:
        return [Edge("http", source_book, source_element, m, ep.__name__, label) for m, ep in matches], []
    return [], [OpenCall("http", source_book, source_element, label, target_host, "no_operation", host=target_host, path=req.path)]


def resolve_rpc_call(
    source_book: str,
    source_element: str,
    call: RpcCall,
    found: Books,
    skipped: dict[str, str],
) -> tuple[list[Edge], list[OpenCall]]:
    svc = call.service
    label = call.rpc
    if svc.book:
        if svc.book not in found:
            why = skipped.get(svc.book, "book not found")
            return [], [OpenCall("grpc", source_book, source_element, label, svc.book, "missing_book", host=why)]
        target_service = found[svc.book]
        rpc_eps = [ep for ep in target_service.endpoints if is_rpc(ep)]
        matches = [ep for ep in rpc_eps if ep.rpc == call.rpc]
        if matches:
            return [Edge("grpc", source_book, source_element, svc.book, ep.__name__, label) for ep in matches], []
        if not rpc_eps and target_service.endpoints:
            return [], [OpenCall("grpc", source_book, source_element, label, svc.book, "kind_mismatch")]
        return [], [OpenCall("grpc", source_book, source_element, label, svc.book, "no_operation")]
    target_host = svc.host or svc.name
    candidates = rpcs_at(found, target_host)
    if not candidates:
        return [], [OpenCall("grpc", source_book, source_element, label, target_host, "unknown_host", host=target_host)]
    matches = [(m, ep) for m, ep in candidates if ep.rpc == call.rpc]
    if matches:
        return [Edge("grpc", source_book, source_element, m, ep.__name__, label) for m, ep in matches], []
    return [], [OpenCall("grpc", source_book, source_element, label, target_host, "no_operation", host=target_host)]


def resolve_invoke(
    source_book: str,
    source_element: str,
    inv: Invoke,
    found: Books,
    skipped: dict[str, str],
) -> tuple[list[Edge], list[OpenCall]]:
    cli = inv.service
    label = str(inv)
    if cli.book:
        if cli.book not in found:
            why = skipped.get(cli.book, "book not found")
            return [], [OpenCall("cmd", source_book, source_element, label, cli.book, "missing_book", host=why)]
        target_service = found[cli.book]
        cmds = [ep for ep in target_service.endpoints if is_command(ep)]
        matches = [cmd for cmd in cmds if answers_command(inv, cmd)]
        if matches:
            return [Edge("cmd", source_book, source_element, cli.book, cmd.__name__, label) for cmd in matches], []
        if not cmds and target_service.endpoints:
            return [], [OpenCall("cmd", source_book, source_element, label, cli.book, "kind_mismatch")]
        return [], [OpenCall("cmd", source_book, source_element, label, cli.book, "no_operation")]
    program_books = [
        (m, ep)
        for m, svc in found.items()
        for ep in svc.endpoints
        if is_command(ep) and ep.program == cli.program
    ]
    if not program_books:
        return [], [OpenCall("cmd", source_book, source_element, label, cli.program, "unknown_host", host=cli.program)]
    matches = [(m, cmd) for m, cmd in program_books if answers_command(inv, cmd)]
    if matches:
        return [Edge("cmd", source_book, source_element, m, cmd.__name__, label) for m, cmd in matches], []
    return [], [OpenCall("cmd", source_book, source_element, label, cli.program, "no_operation", host=cli.program)]


def resolve_flags(
    module: str,
    service: Service[Any],
    found: Books,
    skipped: dict[str, str],
) -> tuple[list[Edge], list[OpenCall]]:
    edges: list[Edge] = []
    opens: list[OpenCall] = []
    acts = actions_of(service, module) if hasattr(service, "endpoints") and hasattr(service, "interactions") else []
    for element in (*acts, *getattr(service, "screens", ())):
        for flag in getattr(element, "reads", ()):
            if not isinstance(flag, Flag) or not flag.book:
                continue
            if flag.book not in found:
                why = skipped.get(flag.book, "book not found")
                opens.append(OpenCall("flag", module, element.__name__, f"flag {flag.key}", flag.book, "missing_book", host=why))
                continue
            target_service = found[flag.book]
            targets = list(target_service.endpoints)
            if not targets:
                opens.append(OpenCall("flag", module, element.__name__, f"flag {flag.key}", flag.book, "no_operation"))
                continue
            for ep in targets:
                edges.append(Edge("flag", module, element.__name__, flag.book, ep.__name__, f"flag {flag.key}"))
    return edges, opens


def resolve_existing_links(module: str, service: Service[Any], found: Books) -> list[Edge]:
    from ostler.book.check import passed_on, references
    from ostler.book.owners import book_of

    edges: list[Edge] = []
    endpoints = getattr(service, "endpoints", ())
    if any(e.passes is not None or e.reaches is not None for e in endpoints):
        for endpoint, call in passed_on(service):
            callee = book_of(call)
            if callee in found and type(call) in getattr(found[callee], "endpoints", ()):
                kind = "passes" if endpoint.passes is not None else "reaches"
                edges.append(Edge(kind, module, endpoint.__name__, callee, type(call).__name__, type(call).route()))
    if hasattr(service, "journeys") and hasattr(service, "matrices"):
        for ref in references(module, service):
            if ref.owner in found and ref.owner != module:
                edges.append(Edge("foreign", module, ref.record.__name__, ref.owner, ref.record.__name__, f"foreign {ref.record.__name__}"))
    for screen in getattr(service, "screens", ()):
        if not hasattr(screen, "attributes"):
            continue
        for _, comp in screen.attributes():
            if comp.lists is not None and isinstance(comp.lists.given, Asked):
                asked_call = comp.lists.given
                if asked_call.book in found and asked_call.call in getattr(found[asked_call.book], "endpoints", ()):
                    edges.append(Edge("asked", module, screen.__name__, asked_call.book, asked_call.call.__name__, asked_call.text))
    if hasattr(service, "endpoints") and hasattr(service, "interactions"):
        for action in actions_of(service, module):
            for emitted in action.emits:
                for other_mod, other_svc in found.items():
                    if other_mod == module:
                        continue
                    for outside in getattr(other_svc, "outside", ()):
                        if outside.heard is not None and outside.heard.name == emitted.name:
                            edges.append(Edge("event", module, action.__name__, other_mod, outside.__name__, emitted.name))
    hosts_to_books: dict[str, set[str]] = {}
    for other_mod, other_svc in found.items():
        if other_mod == module:
            continue
        p_host = page_host(other_svc)
        if p_host:
            hosts_to_books.setdefault(p_host, set()).add(other_mod)
        for ep in getattr(other_svc, "endpoints", ()):
            for h in answering(ep, other_svc):
                hosts_to_books.setdefault(h, set()).add(other_mod)
        for router in getattr(other_svc, "routers", ()):
            for route in router.routes:
                if route.to:
                    hosts_to_books.setdefault(route.to, set()).add(other_mod)
    for runtime in getattr(service, "runtimes", ()):
        if runtime.host:
            for target_mod in sorted(hosts_to_books.get(runtime.host, ())):
                edges.append(Edge("runtime", module, runtime.__name__, target_mod, runtime.host, f"runs {runtime.host}"))
    return edges


def outside_vendor(service: HttpService) -> bool:
    """A third-party HTTP service the stand-in answers for: the parts name its address, and no book stands for it."""
    return bool(service.settings) and not service.host and not service.book


def resolve_unlinked_dependencies(module: str, service: Service[Any], found: Books, skipped: dict[str, str]) -> list[OpenCall]:
    opens: list[OpenCall] = []
    held_http = endpoint_hosts(found)
    held_programs = {ep.program for svc in found.values() for ep in getattr(svc, "endpoints", ()) if is_command(ep)}
    for dep in getattr(service, "dependencies", ()):
        if isinstance(dep, HttpService):
            if dep.book:
                if dep.book not in found:
                    why = skipped.get(dep.book, "book not found")
                    opens.append(OpenCall("http", module, f"dependency {dep.name}", f"HttpService({dep.name!r})", dep.book, "missing_book", host=why))
            elif not outside_vendor(dep):
                target_host = dep.host or dep.name
                if target_host not in held_http:
                    opens.append(OpenCall("http", module, f"dependency {dep.name}", f"HttpService({dep.name!r})", target_host, "unlinked_dependency", host=target_host))
        elif isinstance(dep, CliService):
            if dep.book:
                if dep.book not in found:
                    why = skipped.get(dep.book, "book not found")
                    opens.append(OpenCall("cmd", module, f"dependency {dep.name}", f"CliService({dep.name!r})", dep.book, "missing_book", host=why))
            elif dep.program not in held_programs:
                opens.append(OpenCall("cmd", module, f"dependency {dep.name}", f"CliService({dep.name!r})", dep.program, "unlinked_dependency", host=dep.program))
        elif isinstance(dep, Flag):
            if dep.book:
                if dep.book not in found:
                    why = skipped.get(dep.book, "book not found")
                    opens.append(OpenCall("flag", module, f"flag {dep.key}", f"Flag({dep.key!r})", dep.book, "missing_book", host=why))
    return opens
