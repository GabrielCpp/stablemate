"""What `check` says of the platform statements of a book: runtimes and resources that state what they must, that no other element of
the product names alike, that name only resources a book registers, and routes a request can reach."""

from __future__ import annotations

from typing import Any

from ostler.book.errors import BookError
from ostler.book.eventmap import books as product_books
from ostler.book.links import endpoint_hosts, page_hosts
from ostler.book.platform import Resource, Runtime, filled
from ostler.book.service import Service
from ostler.book.witness import PLATFORM

Held = type[Resource] | type[Runtime]


def _label(element: Held) -> str:
    return f"{'runtime' if issubclass(element, Runtime) else 'resource'} {element.__name__}"


def _kind(element: Held) -> str:
    return "runtime" if issubclass(element, Runtime) else element.kind


def _states(element: Held) -> list[str]:
    missing = []
    if issubclass(element, Resource) and not element.kind:
        missing.append("no kind: state what it is, such as `bucket` or `account`")
    if issubclass(element, Runtime) and not element.host:
        missing.append("no host: state the service name its endpoints and routes use")
    if not element.name:
        missing.append("no name: state the name the platform gives it")
    if issubclass(element, Resource) and element.sends and not element.to:
        missing.append("sends a request and states no `to`: state the host the request goes to")
    return missing


def _words(element: Held, service: Service[Any]) -> list[str]:
    out: list[str] = []
    for environment in service.environments.values():
        for text in [element.name, *(g.who for g in element.grants if isinstance(g.who, str))]:
            try:
                filled(text, environment)
            except BookError as unknown:
                if str(unknown) not in out:
                    out.append(str(unknown))
    return out


def _named_classes(element: Held) -> list[type]:
    named = [g.who for g in element.grants if isinstance(g.who, type)]
    if issubclass(element, Runtime):
        named += [*([element.runs_as] if element.runs_as is not None else []), *element.reaches]
    return list(dict.fromkeys(named))


def platform_faults(service: Service[Any], module: str) -> list[Any]:
    """What the runtimes, resources and routers of this book state that the check holds against the books of the product."""
    from ostler.book.check import Finding, unregistered

    found, _ = product_books(module, service)
    out = unregistered(module, Runtime, service.runtimes, "service.runtimes") + unregistered(module, Resource, service.resources, "service.resources")
    registered = {resource for loaded in found.values() for resource in loaded.resources}
    elements: list[Held] = [*service.runtimes, *service.resources]
    for element in elements:
        label = _label(element)
        out += [Finding(label, f"states {said}") for said in _states(element)]
        out += [Finding(label, unknown) for unknown in _words(element, service)]
        out += [Finding(label, f"names `{named.__name__}`, which no book of the product registers in `resources`: register it or name an account that exists")
                for named in _named_classes(element) if named not in registered]
    out += _duplicates(module, service, found)
    out += _routes(service)
    out += _unseen(service)
    out += _hosts(service, found)
    return out


def _duplicates(module: str, service: Service[Any], found: dict[str, Service[Any]]) -> list[Any]:
    from ostler.book.check import Finding

    out: list[Any] = []
    mine: dict[tuple[str, str], Held] = {}
    for element in [*service.runtimes, *service.resources]:
        key = (_kind(element), element.name)
        if not element.name:
            continue
        if key in mine:
            out.append(Finding(_label(element), f"shares the name `{element.name}` with {mine[key].__name__}, which the platform holds once: give each its own name"))
            continue
        mine[key] = element
        for other_module, other in found.items():
            if other_module == module:
                continue
            for twin in [*other.runtimes, *other.resources]:
                if (_kind(twin), twin.name) == key:
                    out.append(Finding(_label(element), f"shares the name `{element.name}` with {twin.__name__} of {other_module}, "
                                       "which the platform holds once: give each its own name"))
    return out


def _routes(service: Service[Any]) -> list[Any]:
    from ostler.book.check import Finding

    out: list[Any] = []
    for router in service.routers:
        for index, route in enumerate(router.routes):
            sample = route.sample()
            first = next((earlier for earlier in router.routes[:index] if earlier.matches(sample)), None)
            if first is not None:
                out.append(Finding(f"router {router.__name__}", f"route `{route.path}` is never reached: `{first.path}` takes `{sample}` first, "
                                   "so put the narrower route before it or delete this one"))
    return out


def _unseen(service: Service[Any]) -> list[Any]:
    from ostler.book.check import Finding

    registered = {"router": service.routers, "runtime": service.runtimes, "resource": service.resources}
    return [Finding(f"{u.kind} {u.of.__name__}", f"Unseen names `{u.of.__name__}`, which the service does not register in `service.{u.kind}s`: "
                    "register it or delete the Unseen") for u in service.unseen if u.kind in PLATFORM and u.of not in registered[u.kind]]


def _hosts(service: Service[Any], found: dict[str, Service[Any]]) -> list[Any]:
    from ostler.book.check import Finding

    known = endpoint_hosts(found) | page_hosts(found) | {route.to for loaded in found.values() for router in loaded.routers for route in router.routes}
    return [Finding(_label(runtime), f"runs host `{runtime.host}`, which no endpoint, page or route of any loaded book has: "
                    "declare the host's book or correct the host", told=True) for runtime in service.runtimes if runtime.host and runtime.host not in known]
