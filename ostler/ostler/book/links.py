"""Which endpoint of which book answers a request a screen or a resource declares. A screen's `sends` and the `given` of its
lists name requests by verb and path, and so does a resource's `sends`. The page's own host is where a screen's request starts
and a resource's `to` is where its own starts, the surface's `calls` and a router of the product move it to the host that
answers, and the endpoints of that host in the product's books are what answers it."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from typing import Any, Iterator

from ostler.book.eventmap import Books, books as product_books
from ostler.book.http import Endpoint
from ostler.book.pagesurface import PageSurface
from ostler.book.platform import Resource
from ostler.book.routing import Route, Router
from ostler.book.screen import Screen
from ostler.book.service import Service

PARAMETER = re.compile(r"\{[^{}/]+\}")
DECLARED = "declare the endpoint in that host's book or correct the request"


@dataclass(frozen=True)
class Ask:
    """One request a screen or a resource declares: the book, the asker, the verb, the path and the text the book states it by."""

    module: str
    asker: type[Screen] | type[Resource]
    method: str
    path: str
    text: str


@dataclass(frozen=True)
class Link:
    """An ask with the host that answers it, the router and route it went through, the path as the owner's book states it
    and the endpoints, each with its book, that answer it."""

    ask: Ask
    host: str
    router: type[Router] | None
    route: Route | None
    answers: tuple[tuple[str, type[Endpoint]], ...]
    path: str = ""
    router_in: str = ""


def page_host(service: Service[Any]) -> str | None:
    """The host that serves the pages of a book: the `host` of its surface class, when that is a page surface."""
    surface = service.surface
    return surface.host if isinstance(surface, type) and issubclass(surface, PageSurface) else None


def default_host(service: Service[Any]) -> str:
    """The host an endpoint that names none is reached at. The HTTP client sends it to its own base address, which the book's
    surface hands it in code, so the book states no name. The name read here is the service's own when its environment has a
    host of that name, else the environment's only host."""
    environment = service.environments.get(service.default_environment) or next(iter(service.environments.values()), None)
    hosts = environment.hosts if environment is not None else {}
    if service.name in hosts:
        return service.name
    return next(iter(hosts)) if len(hosts) == 1 else ""


def asks(module: str, service: Service[Any]) -> Iterator[Ask]:
    """One ask per request the screens of a book declare in `sends` or in a list's `given`, once per screen, and one per request a
    resource declares in `sends`."""
    for resource in service.resources:
        for wanted in resource.sends:
            method, path = getattr(wanted, "method", None), getattr(wanted, "path", None)
            if isinstance(method, str) and isinstance(path, str):
                yield Ask(module, resource, method, path, getattr(wanted, "text", f"{method} {path}"))
    for screen in service.screens if page_host(service) is not None else ():
        given = (component.lists.given for _, component in screen.attributes() if component.lists is not None)
        seen: dict[tuple[str, str], Ask] = {}
        for wanted in (*screen.sends, *given):
            method, path = getattr(wanted, "method", None), getattr(wanted, "path", None)
            if isinstance(method, str) and isinstance(path, str):
                seen.setdefault((method, path), Ask(module, screen, method, path, getattr(wanted, "text", f"{method} {path}")))
        yield from seen.values()


def _segments(path: str) -> list[str]:
    return [part for part in path.split("/") if part]


def answers_path(asked: str, declared: str) -> bool:
    """Whether an endpoint at `declared` answers a request at `asked`: the asked path is a prefix of it on segment
    boundaries, and a `{name}` segment on either side stands for one segment."""
    wanted, held = _segments(asked), _segments(declared)
    return len(wanted) <= len(held) and all(a == b or PARAMETER.fullmatch(a) or PARAMETER.fullmatch(b) for a, b in zip(wanted, held))


def routers_of(found: Books) -> dict[str, list[tuple[str, type[Router]]]]:
    table: dict[str, list[tuple[str, type[Router]]]] = {}
    for module, service in found.items():
        for router in service.routers:
            table.setdefault(router.host, []).append((module, router))
    return table


def endpoints_at(found: Books, host: str) -> list[tuple[str, type[Endpoint]]]:
    return [(module, endpoint) for module, service in found.items() for endpoint in service.endpoints
            if (endpoint.host or default_host(service)) == host]


def endpoint_hosts(found: Books) -> set[str]:
    return {endpoint.host or default_host(service) for service in found.values() for endpoint in service.endpoints}


def page_hosts(found: Books) -> set[str]:
    return {host for service in found.values() if (host := page_host(service)) is not None}


def _prefix(path: str, calls: dict[str, str]) -> str | None:
    held = [key for key in calls if path == key.rstrip("/") or path.startswith(key.rstrip("/") + "/")]
    return max(held, key=lambda key: len(key.rstrip("/"))) if held else None


def resolve(found: Books, ask: Ask, start: str, calls: dict[str, str], routers: dict[str, list[tuple[str, type[Router]]]]) -> Link:
    host, path, router, route, router_in = start, ask.path, None, None, ""
    prefix = _prefix(ask.path, calls)
    if prefix is not None:
        host = calls[prefix]
    elif start in routers:
        router_in, held = routers[start][0]
        route = held.route_of(ask.path)
        if route is not None:
            router, host, path = held, route.to, route.dropped(ask.path)
    answering = tuple((module, endpoint) for module, endpoint in endpoints_at(found, host)
                      if endpoint.method == ask.method and answers_path(path, endpoint.path))
    return Link(ask, host, router, route, answering, path, router_in if router is not None else "")


def links(found: Books) -> list[Link]:
    """Every ask of every book of `found`, resolved."""
    routers = routers_of(found)
    out: list[Link] = []
    for module, service in found.items():
        start = page_host(service)
        calls = dict(getattr(service.surface, "calls", {}))
        for ask in asks(module, service):
            if issubclass(ask.asker, Resource):
                if ask.asker.to:
                    out.append(resolve(found, ask, ask.asker.to, {}, routers))
            elif start is not None:
                out.append(resolve(found, ask, start, calls, routers))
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


def _named(link: Link) -> str:
    return f"{'resource' if issubclass(link.ask.asker, Resource) else 'screen'} {link.ask.asker.__name__}"


def link_faults(service: Service[Any], module: str) -> list[Any]:
    """What this book's asks and routers say that the books of the product contradict: a router its service does not list,
    an ask no endpoint of its host answers, asks that reach a host no book covers, a route to a host nothing has and two
    routers on one host."""
    from ostler.book.check import Finding, unregistered

    found, skipped = product_books(module, service)
    out = unregistered(module, Router, service.routers, "service.routers")
    held, pages, routers = endpoint_hosts(found), page_hosts(found), routers_of(found)
    mine = [link for link in links(found) if link.ask.module == module]
    for link in mine:
        if link.host in held and not link.answers:
            how = f", which goes to `{link.host}`" + (f" through {link.router.__name__} `{link.route.path}`" if link.router and link.route else "")
            problem = (f"asks `{link.ask.method} {link.ask.path}`{how}, and no endpoint at `{link.host}` answers "
                       f"`{link.ask.method} {link.path}`: {DECLARED}")
            finding = Finding(_named(link), problem)
            if finding not in out:
                out.append(finding)
    open_hosts = sorted({link.host for link in mine if link.host not in held and link.host not in pages})
    if open_hosts:
        count = sum(link.host in open_hosts for link in mine)
        names = ", ".join(f"`{host}`" for host in open_hosts)
        out.append(Finding(f"book {module}", f"{count} ask{'s' if count != 1 else ''} go to {'a host' if len(open_hosts) == 1 else 'hosts'} no endpoint "
                           f"or page of any loaded book has: {names}. State `calls` on the surface or a Router at that host", told=True))
    known = held | pages | set(routers) | {runtime.host for loaded in found.values() for runtime in loaded.runtimes}
    for router in service.routers:
        for route in router.routes:
            if route.to not in known:
                out.append(Finding(f"router {router.__name__}", f"route `{route.path}` goes to `{route.to}`, which is no endpoint host, page host or router "
                                   "host of any loaded book: declare the host's book or correct the route"
                                   + (f" (not read: {', '.join(skipped)})" if skipped else ""), blocks=not skipped, told=bool(skipped)))
    for host, claimed in routers.items():
        if len(claimed) > 1 and any(owner == module for owner, _ in claimed):
            names = " and ".join(address(owner, router) for owner, router in claimed)
            out.append(Finding(f"router host {host}", f"{names} both claim host `{host}`: keep one router for it"))
    return out + stays(module, service, mine) + quiet(module, service)


def stays(module: str, service: Service[Any], mine: list[Link]) -> list[Any]:
    """The note for the asks of a page that stay at its own host with no router there and no `calls` entry, where no endpoint answers."""
    from ostler.book.check import Finding

    own = page_host(service)
    staying = [link for link in mine if link.router is None and link.host == own and not link.answers and issubclass(link.ask.asker, Screen)]
    if own is None or not staying:
        return []
    count = len(staying)
    return [Finding(f"book {module}", f"{count} ask{' stays' if count == 1 else 's stay'} at the page's own host {own}, where no endpoint answers: "
                    "state a Router at that host or calls on the surface", told=True)]


def quiet(module: str, service: Service[Any]) -> list[Any]:
    """The note for each screen of a page book that states no request, in `sends` or as the `given` of a list."""
    from ostler.book.check import Finding

    if page_host(service) is None:
        return []
    asking = {ask.asker for ask in asks(module, service)}
    return [Finding(f"screen {screen.__name__}", "states no request: state in sends each request the page sends, or decline the note when it sends none", told=True)
            for screen in service.screens if not screen.sends and screen not in asking]


def book_notes(found_in: dict[str, str]) -> list[str]:
    return [f"{name} cannot be loaded: {why}" for name, why in found_in.items()]


def explain_screen(module: str, service: Service[Any], screen: type[Screen]) -> None:
    found, skipped = product_books(module, service)
    for line in book_notes(skipped):
        print(line)
    mine = [link for link in links(found) if link.ask.module == module and link.ask.asker is screen]
    if mine:
        print("asks:")
        for link in mine:
            print(f"    {reaches(link, ' (no book)')}")


def explain_endpoint(module: str, service: Service[Any], endpoint: type[Endpoint]) -> None:
    found, skipped = product_books(module, service)
    for line in book_notes(skipped):
        print(line)
    askers = list(dict.fromkeys(_asking(link) for link in links(found) if (module, endpoint) in link.answers))
    if askers:
        print("asked by:")
        for asker in askers:
            print(f"    {asker}")


def system(module: str, service: Service[Any]) -> tuple[list[tuple[str, type[Router]]], list[Link], list[Link], dict[str, str]]:
    found, skipped = product_books(module, service)
    every = links(found)
    return ([pair for held in routers_of(found).values() for pair in held],
            [link for link in every if link.answers], [link for link in every if not link.answers], skipped)


def _link_fields(link: Link) -> dict[str, Any]:
    return {"asker": _asking(link), "method": link.ask.method, "path": link.ask.path, "host": link.host, "resolved": link.path,
            "answers": [address(module, endpoint) for module, endpoint in link.answers],
            "router": address(link.router_in, link.router) if link.router is not None else None,
            "route": link.route.path if link.route is not None else None}


def cmd_system(service: Service[Any], args: argparse.Namespace) -> int:
    routers, placed, unplaced, skipped = system(args.service, service)
    from ostler.book import platformread

    found = product_books(args.service, service)[0]
    for line in book_notes(skipped):
        print(line, file=sys.stderr)
    if args.json:
        print(json.dumps({
            "routers": [{"router": address(module, router), "host": router.host,
                         "routes": [{"path": r.path, "to": r.to, "drops": r.drops} for r in router.routes]} for module, router in routers],
            "runtimes": platformread.runtime_fields(found), "resources": platformread.resource_fields(found),
            "links": [_link_fields(link) for link in placed],
            "open": [{"asker": _asking(link), "method": link.ask.method, "path": link.ask.path, "host": link.host} for link in unplaced],
        }, indent=2))
        return 0
    for module, router in routers:
        print(f"router {address(module, router)} at {router.host}")
        for route in router.routes:
            print(f"  {route.line()}")
    for line in platformread.lines(found):
        print(line)
    for link in placed:
        print(f"link {_asking(link)} {reaches(link)}")
    for link in unplaced:
        print(f"open {_asking(link)} {reaches(link)}")
    return 0


def add_parser(sub: Any) -> None:
    parser = sub.add_parser("system", help="print the product's routers, which endpoint answers each request a screen declares, and the requests nothing answers")
    parser.add_argument("service")
    parser.add_argument("--json", action="store_true", help="print the routers, links and open asks as JSON")
