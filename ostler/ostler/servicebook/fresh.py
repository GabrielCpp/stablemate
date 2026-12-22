"""The values a new copy of a stack starts with: secrets nobody saw before, and ports nothing holds."""

from __future__ import annotations

import secrets
import socket
import string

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
