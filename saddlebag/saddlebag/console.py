"""What every command shares: print a result, print an error, ask the store a question."""

from __future__ import annotations

import json
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from saddlebag.protocol import Reply


def emit(data: object) -> None:
    json.dump(data, sys.stdout, indent=2)
    sys.stdout.write("\n")


def error(message: str, code: int) -> int:
    print(f"saddlebag: {message}", file=sys.stderr)
    return code


def ask(verb: str, args: dict[str, object] | None = None) -> Reply | int:
    """The reply of the store, or the exit code once its refusal is printed."""
    from saddlebag import protocol, route
    from saddlebag.protocol import DaemonNotRunning, Request
    from saddlebag.store import RouteError, StoreUnavailable

    try:
        reply = route.choose().ask(Request(verb, args or {}))
    except (DaemonNotRunning, StoreUnavailable, RouteError) as exc:
        return error(str(exc), 1)
    except protocol.ProtocolError as exc:
        return error(f"the daemon sent an unreadable reply: {exc}", 1)
    if not reply.ok:
        return error(reply.error or f"{verb} failed", 1)
    return reply
