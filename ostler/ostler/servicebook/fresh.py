"""The values a new copy of a stack starts with: secrets nobody saw before, and ports nothing holds."""

from __future__ import annotations

import secrets
import socket
import string
from collections.abc import Collection, Mapping

STACK_PORTS = range(20000, 32768)


def new_secret() -> str:
    letters = string.ascii_letters + string.digits
    return "Aa1-" + "".join(secrets.choice(letters) for _ in range(28))


def free_ports(count: int, *, besides: Collection[int] = ()) -> list[int]:
    """Ports nothing holds, below the ones a system gives to outgoing connections, so none of those takes one before the stack starts."""
    held: list[socket.socket] = []
    for port in secrets.SystemRandom().sample(STACK_PORTS, len(STACK_PORTS)):
        if port in besides:
            continue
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


def still_free(ports: Mapping[str, int]) -> dict[str, int]:
    """The ports of a copy that was taken down which nothing listens on. A closed connection that still lingers on one does not hold it."""
    kept: dict[str, int] = {}
    for name, port in ports.items():
        with socket.socket() as each:
            each.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                each.bind(("127.0.0.1", port))
            except OSError:
                continue
            kept[name] = port
    return kept
