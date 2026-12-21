"""The values a new copy of a stack starts with: secrets nobody saw before, and ports nothing holds."""

from __future__ import annotations

import secrets
import socket
import string


def new_secret() -> str:
    letters = string.ascii_letters + string.digits
    return "Aa1-" + "".join(secrets.choice(letters) for _ in range(28))


def free_ports(count: int) -> list[int]:
    held = [socket.socket() for _ in range(count)]
    for each in held:
        each.bind(("127.0.0.1", 0))
    ports = [int(each.getsockname()[1]) for each in held]
    for each in held:
        each.close()
    return ports
