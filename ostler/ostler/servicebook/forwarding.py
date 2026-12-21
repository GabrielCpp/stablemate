"""Where a call arrives once the gateway it was made to has passed it on."""

from __future__ import annotations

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
