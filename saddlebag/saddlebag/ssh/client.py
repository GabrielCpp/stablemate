"""Ask the ``serve`` behind the SSH socket a question of saddlebag's own."""

from __future__ import annotations

import socket
import sys
from collections.abc import Callable

from saddlebag.models import SSH_KEY
from saddlebag.protocol import Reply, Request
from saddlebag.ssh.address import address
from saddlebag.ssh.wire import ASK_SADDLEBAG, CHANGES, EXTENSION, SUCCESS, Reader, WireError, string
from saddlebag.store import StoreUnavailable

TIMEOUT_S = 60.0
WINDOWS_PIPE_BUSY = 231
PIPE_TRIES = 200


class Stranger(StoreUnavailable):
    """Another program answers at the SSH socket's address."""


def ask(request: Request, at: str | None = None) -> Reply | None:
    """The reply of the ``serve`` at ``at``, or None when nothing answers there."""
    where = at or address()
    message = string(bytes([EXTENSION]) + string(ASK_SADDLEBAG) + string(request.to_json().encode()))
    try:
        raw = _through_pipe(where, message) if sys.platform == "win32" else _through_socket(where, message)
    except (FileNotFoundError, ConnectionRefusedError):
        return None
    except (OSError, WireError) as exc:
        raise Stranger(f"what listens on {where} did not answer saddlebag: {exc}") from exc
    if not raw.startswith(SUCCESS):
        raise Stranger(f"another program's SSH agent answers on {where}. Stop it, then start saddlebag serve")
    return Reply.from_json(Reader(raw[1:]).string().decode())


def through_serve(request: Request) -> Reply | None:
    """The reply of a keyring ``serve`` to a change of an SSH key, or None when this process does the change itself."""
    if request.verb not in CHANGES or request.args.get("field") != SSH_KEY:
        return None
    try:
        status = ask(Request("status"))
    except Stranger:
        return None
    if status is None or status.result.get("store") != "keyring":
        return None
    return ask(request)


def reload_serve() -> None:
    """Ask a running ``serve`` to refresh its in-memory vault after an import or removal."""
    try:
        ask(Request("reload"))
    except Stranger:
        pass


def _message(read: Callable[[int], bytes]) -> bytes:
    def exactly(size: int) -> bytes:
        got = b""
        while len(got) < size:
            piece = read(size - len(got))
            if not piece:
                raise WireError("the answer ends early")
            got += piece
        return got

    return exactly(int.from_bytes(exactly(4), "big"))


def _through_socket(where: str, message: bytes) -> bytes:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(TIMEOUT_S)
        conn.connect(where)
        conn.sendall(message)
        return _message(conn.recv)


def _through_pipe(where: str, message: bytes) -> bytes:
    import time

    for left in range(PIPE_TRIES, 0, -1):
        try:
            with open(where, "r+b", buffering=0) as pipe:
                pipe.write(message)
                return _message(lambda size: pipe.read(size) or b"")
        except OSError as exc:
            if getattr(exc, "winerror", None) != WINDOWS_PIPE_BUSY or left == 1:
                raise
            time.sleep(0.05)
    raise WireError("the pipe stays busy")
