"""Where a call arrives once the gateway it was made to has passed it on."""

from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import urlsplit

from ostler.servicebook.stack import Stack


def arrived(stack: Stack, url: str) -> tuple[str, str]:
    """The address and the path of the service that answers `url`, through the `forwards` of stack.yml."""
    place, addresses = urlsplit(url), stack.addresses()
    asked = f"{place.scheme}://{place.netloc}"
    for part in stack.answering():
        if part.address is None or addresses[part.address] != asked:
            continue
        for prefix in sorted(part.forwards, key=len, reverse=True):
            if place.path.startswith(f"{prefix}/"):
                address, slash, base = part.forwards[prefix].partition("/")
                return addresses[address], f"{slash}{base}{place.path.removeprefix(prefix)}"
    return asked, place.path


def own_paths(stack: Stack, service: str, path: str) -> Iterator[str]:
    """The paths a call to a service may have of its own: as it came, and without the prefix a gateway passed on with it."""
    yield path
    for part in stack.parts.values():
        for prefix, target in part.forwards.items():
            address, slash, base = target.partition("/")
            if path.startswith(f"{prefix}/") and stack.behind(address).name == service:
                yield f"{slash}{base}{path.removeprefix(prefix)}"
