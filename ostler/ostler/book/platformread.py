"""The runtimes and resources of the product's books as `book system` prints them, as text and as JSON."""

from __future__ import annotations

from typing import Any

from ostler.book.eventmap import Books
from ostler.book.platform import Grant, Resource, Runtime


def address(module: str, cls: type) -> str:
    return f"{module}:{cls.__name__}"


def _owners(found: Books) -> dict[type, str]:
    return {resource: module for module, service in found.items() for resource in service.resources}


def _who(grant: Grant, owners: dict[type, str]) -> str:
    return address(owners.get(grant.who, ""), grant.who) if isinstance(grant.who, type) and grant.who in owners else grant.text().split(" ")[0]


def runtimes_of(found: Books) -> list[tuple[str, type[Runtime]]]:
    return [(module, runtime) for module, service in found.items() for runtime in service.runtimes]


def resources_of(found: Books) -> list[tuple[str, type[Resource]]]:
    return [(module, resource) for module, service in found.items() for resource in service.resources]


def lines(found: Books) -> list[str]:
    """The text lines of every runtime and resource, a resource followed by its grants."""
    out = [f"runtime {address(module, runtime)} at {runtime.host} ({runtime.name})" for module, runtime in runtimes_of(found)]
    for module, resource in resources_of(found):
        out.append(f"resource {address(module, resource)} {resource.kind} ({resource.name})")
        out += [f"  grant {grant.text()}" for grant in resource.grants]
    return out


def runtime_fields(found: Books) -> list[dict[str, Any]]:
    owners = _owners(found)
    return [{"runtime": address(module, runtime), "host": runtime.host, "name": runtime.name,
             "runs_as": address(owners[runtime.runs_as], runtime.runs_as) if runtime.runs_as in owners else None,
             "grants": [{"who": _who(g, owners), "may": g.may, "within": g.within} for g in runtime.grants],
             "reaches": [address(owners[r], r) if r in owners else r.__name__ for r in runtime.reaches]}
            for module, runtime in runtimes_of(found)]


def resource_fields(found: Books) -> list[dict[str, Any]]:
    owners = _owners(found)
    return [{"resource": address(module, resource), "kind": resource.kind, "name": resource.name,
             "grants": [{"who": _who(g, owners), "may": g.may, "within": g.within} for g in resource.grants],
             "sends": [{"method": getattr(s, "method", ""), "path": getattr(s, "path", "")} for s in resource.sends], "to": resource.to}
            for module, resource in resources_of(found)]
