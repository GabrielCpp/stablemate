"""The values a new copy of a stack starts with: secrets nobody saw before, and ports nothing holds."""

from __future__ import annotations

import random
import secrets
import socket
import string
from collections.abc import Iterable, Mapping

STACK_PORTS = range(20000, 32768)


def new_secret() -> str:
    letters = string.ascii_letters + string.digits
    return "Aa1-" + "".join(secrets.choice(letters) for _ in range(28))


def free_ports(count: int) -> list[int]:
    """Ports nothing holds, below the ones a system gives to outgoing connections, so none of those takes one before the stack starts."""
    held: list[socket.socket] = []
    for port in secrets.SystemRandom().sample(STACK_PORTS, len(STACK_PORTS)):
        each = socket.socket()
        try:
            each.bind(("127.0.0.1", port))
        except OSError:
            each.close()
            continue
        held.append(each)
        if len(held) == count:
            break
    ports = [int(each.getsockname()[1]) for each in held]
    for each in held:
        each.close()
    return ports


def ports_of(copy: str, names: Iterable[str], kept: Mapping[str, int]) -> dict[str, int]:
    """The port of each service of a copy, the ones it *kept* first. The same copy gets the same ports each time it starts, so an image that holds an address is not built again. A service whose port something listens on gets the next one of its own order. A closed connection that still lingers on a port does not hold it."""
    ports = dict(kept)
    for name in names:
        if name in ports:
            continue
        for port in random.Random(f"{copy} {name}").sample(STACK_PORTS, len(STACK_PORTS)):
            if port not in ports.values() and _nothing_listens(port):
                ports[name] = port
                break
        else:
            raise OSError(f"{name} found no port free between {STACK_PORTS.start} and {STACK_PORTS.stop - 1}")
    return ports


def _nothing_listens(port: int) -> bool:
    with socket.socket() as each:
        each.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            each.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True
