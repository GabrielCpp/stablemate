"""Doubles for the flag service of a book: an in-memory service, and a stdlib server that speaks the stand-in's admin API."""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from ostler.book.dependencies import Flag
from ostler.book.flags import FlagRead, UnknownFlag


class FakeFlags:
    """A flag service that keeps values in memory. The app under test reads through `read`, which logs what it returned.
    `lag` withholds a new value from that many reads. A flag whose key is not in `known` does not exist."""

    observed = True

    def __init__(self, new: str = "off", known: set[str] | None = None, lag: int = 0) -> None:
        self.new = new
        self.known = known
        self.lag = lag
        self.values: dict[tuple[str, str], str] = {}
        self.stale: dict[tuple[str, str], tuple[str | None, int]] = {}
        self.log: list[tuple[int, FlagRead]] = []
        self.seq = 0

    def exists(self, flag: Flag) -> None:
        if self.known is not None and flag.key not in self.known:
            raise UnknownFlag(flag.key)

    def value(self, flag: Flag, user: str) -> str | None:
        self.exists(flag)
        return self.values.get((flag.key, user))

    def new_user(self, flag: Flag) -> str:
        self.exists(flag)
        return self.new

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]:
        self.exists(flag)
        key = (flag.key, user)
        before = self.values.get(key)
        self.values[key] = value
        if self.lag:
            self.stale[key] = (before, self.lag)

        def undo() -> str | None:
            if before is None:
                self.values.pop(key, None)
            else:
                self.values[key] = before
            self.stale.pop(key, None)
            return before or self.new

        return undo

    def clear(self, flag: Flag, user: str) -> str | None:
        self.values.pop((flag.key, user), None)
        self.stale.pop((flag.key, user), None)
        return self.new

    def mark(self) -> int:
        return self.seq

    def reads(self, since: int) -> list[FlagRead]:
        return [read for seq, read in self.log if seq > since]

    def read(self, flag: Flag, user: str, part: str) -> str:
        """The evaluation the app makes for a user: the value it gets, logged as a read."""
        key = (flag.key, user)
        got = self.values.get(key, self.new)
        if key in self.stale:
            before, left = self.stale[key]
            got = before or self.new
            if left <= 1:
                del self.stale[key]
            else:
                self.stale[key] = (before, left - 1)
        self.seq += 1
        self.log.append((self.seq, FlagRead(flag.key, user, part, got)))
        return got


class AdminServer:
    """The admin API of the flag stand-in over HTTP, on a port of its own, backed by a `FakeFlags`."""

    def __init__(self, flags: FakeFlags) -> None:
        self.flags = flags
        self.requests: list[tuple[str, str]] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return None

            def reply(self, status: int, body: Any = None) -> None:
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_any(self) -> None:
                owner.requests.append((self.command, self.path))
                parsed = urllib.parse.urlsplit(self.path)
                parts = [urllib.parse.unquote(p) for p in parsed.path.split("/")[1:]]
                if parts == ["admin", "mark"]:
                    return self.reply(200, {"seq": owner.flags.seq})
                if parts == ["admin", "reads"]:
                    since = int(urllib.parse.parse_qs(parsed.query)["since"][0])
                    return self.reply(200, [{"seq": s, "flag": r.flag_key, "user": r.user, "part": r.part, "value": r.value}
                                            for s, r in owner.flags.log if s > since])
                if len(parts) == 5 and parts[:2] == ["admin", "flags"] and parts[3] == "users":
                    flag, user = Flag(parts[2], ("on", "off")), parts[4]
                    if owner.flags.known is not None and flag.key not in owner.flags.known:
                        return self.reply(404, {"error": f"no flag {flag.key}"})
                    if self.command == "GET":
                        return self.reply(200, {"value": owner.flags.values.get((flag.key, user)), "new_user": owner.flags.new})
                    if self.command == "PUT":
                        size = int(self.headers.get("Content-Length", "0"))
                        value = json.loads(self.rfile.read(size))["value"]
                        before = owner.flags.values.get((flag.key, user))
                        owner.flags.values[(flag.key, user)] = value
                        return self.reply(200, {"before": before})
                    if self.command == "DELETE":
                        owner.flags.values.pop((flag.key, user), None)
                        return self.reply(204)
                self.reply(404, {"error": "no such route"})

            do_GET = do_PUT = do_DELETE = handle_any

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> AdminServer:
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
