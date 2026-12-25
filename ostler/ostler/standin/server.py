"""A stdlib-only stand-in for LaunchDarkly and for the HTTP services an app calls: SDK flag endpoints, an event sink, a
recording forwarder with told answers, and an admin API."""

from __future__ import annotations

import argparse
import base64
import json
import os
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, cast
from urllib.parse import unquote, urlsplit

from ostler.standin.services import SERVICES_ENV, Services, forward

FLAGS_ENV = "STANDIN_FLAGS"
PARTS = "parts"
SERVICES = "services"
READ_KINDS = ("feature", "debug")
HEARTBEAT_SECONDS = 15
Frames = queue.Queue[tuple[str, dict[str, Any]]]


class Flags:
    """The flags the stand-in serves, their per-user values and the reads recorded."""

    def __init__(self, definitions: list[dict[str, Any]]) -> None:
        self.lock = threading.Lock()
        self.values = {item["key"]: list(item["values"]) for item in definitions}
        self.versions = dict.fromkeys(self.values, 1)
        self.users: dict[str, dict[str, Any]] = {key: {} for key in self.values}
        self.reads: list[dict[str, Any]] = []
        self.streams: dict[Frames, Callable[[str], tuple[str, dict[str, Any]]]] = {}

    def offer(self, key: str, values: list[Any]) -> None:
        """Takes in a flag nobody declared when the stand-in started."""
        with self.lock:
            if key not in self.values:
                self.values[key], self.versions[key], self.users[key] = values, 1, {}

    def subscribe(self, user: str | None = None) -> Frames:
        """A stream of SDK frames: the whole of every flag for a server SDK, or one user's values for a client SDK
        when `user` is given. It opens with a `put` and gets a `patch` for each change after."""
        stream: Frames = queue.Queue()
        with self.lock:
            if user is None:
                self.streams[stream] = lambda key: ("patch", {"path": f"/flags/{key}", "data": self.config(key)})
                stream.put(("put", {"path": "/", "data": self.snapshot()}))
            else:
                self.streams[stream] = lambda key: ("patch", {"key": key, **self.evaluation(key, user)})
                stream.put(("put", {key: self.evaluation(key, user) for key in self.values}))
        return stream

    def unsubscribe(self, stream: queue.Queue[tuple[str, dict[str, Any]]]) -> None:
        with self.lock:
            self.streams.pop(stream, None)

    def snapshot(self) -> dict[str, Any]:
        return {"flags": {key: self.config(key) for key in self.values}, "segments": {}}

    def changed(self, key: str) -> None:
        self.versions[key] += 1
        for stream, frame in self.streams.items():
            stream.put(frame(key))

    def new_user(self, key: str) -> Any:
        return self.values[key][-1]

    def put(self, key: str, user: str, value: Any) -> Any:
        with self.lock:
            before = self.users[key].get(user)
            if before != value:
                self.users[key][user] = value
                self.changed(key)
            return before

    def delete(self, key: str, user: str) -> None:
        with self.lock:
            if self.users[key].pop(user, None) is not None:
                self.changed(key)

    def value_for(self, key: str, user: str) -> Any:
        with self.lock:
            return self.users[key].get(user, self.new_user(key))

    def record(self, flag: str, user: str, part: str, value: Any) -> None:
        with self.lock:
            self.reads.append({"seq": len(self.reads) + 1, "flag": flag, "user": user,
                               "part": part, "value": value})

    def mark(self) -> int:
        with self.lock:
            return len(self.reads)

    def reads_since(self, since: int) -> list[dict[str, Any]]:
        with self.lock:
            return [read for read in self.reads if read["seq"] > since]

    def config(self, key: str) -> dict[str, Any]:
        values = self.values[key]
        last = len(values) - 1
        targets = [
            {"values": sorted(user for user, value in self.users[key].items() if value == name),
             "variation": index}
            for index, name in enumerate(values)
            if any(value == name for value in self.users[key].values())
        ]
        return {
            "key": key, "version": self.versions[key], "on": True, "variations": list(values),
            "offVariation": last, "fallthrough": {"variation": last}, "targets": targets,
            "contextTargets": [], "rules": [], "prerequisites": [], "trackEvents": True,
            "trackEventsFallthrough": False, "debugEventsUntilDate": None, "deleted": False,
            "salt": key, "clientSide": True,
            "clientSideAvailability": {"usingMobileKey": True, "usingEnvironmentId": True},
        }

    def all_configs(self) -> dict[str, Any]:
        with self.lock:
            return self.snapshot()

    def evaluated(self, user: str) -> dict[str, Any]:
        with self.lock:
            return {key: self.evaluation(key, user) for key in self.values}

    def evaluation(self, key: str, user: str) -> dict[str, Any]:
        values = self.values[key]
        value = self.users[key].get(user, values[-1])
        return {"value": value, "variation": values.index(value), "version": self.versions[key], "trackEvents": True}


def context_key(context: Any) -> str:
    if not isinstance(context, dict):
        return ""
    if "key" in context:
        return str(context["key"])
    for item in context.values():
        if isinstance(item, dict) and "key" in item:
            return str(item["key"])
    return ""


def event_user(event: dict[str, Any]) -> str:
    for field in ("context", "user"):
        found = context_key(event.get(field))
        if found:
            return found
    keys = event.get("contextKeys")
    if isinstance(keys, dict) and keys:
        return str(next(iter(keys.values())))
    return str(event.get("contextKey") or event.get("userKey") or "")


def decode_context(encoded: str) -> Any:
    padded = encoded + "=" * (-len(encoded) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    @property
    def flags(self) -> Flags:
        return cast(StandIn, self.server).flags

    @property
    def services(self) -> Services:
        return cast(StandIn, self.server).services

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        self.dispatch("GET")

    def do_PUT(self) -> None:
        self.dispatch("PUT")

    def do_DELETE(self) -> None:
        self.dispatch("DELETE")

    def do_POST(self) -> None:
        self.dispatch("POST")

    def do_PATCH(self) -> None:
        self.dispatch("PATCH")

    def do_REPORT(self) -> None:
        self.dispatch("REPORT")

    def do_OPTIONS(self) -> None:
        self.send(204, None)

    def dispatch(self, method: str) -> None:
        raw = self.read_body()
        split = urlsplit(self.path)
        segments = [unquote(item) for item in split.path.split("/")[1:]]
        if len(segments) >= 4 and segments[0] == SERVICES and segments[2] == PARTS:
            prefix = "/" + "/".join(split.path.split("/")[1:5])
            rest = split.path[len(prefix):] or "/"
            self.service(method, segments[1], segments[3], rest, split.query, raw)
            return
        part = ""
        if len(segments) >= 2 and segments[0] == PARTS:
            part = segments[1]
            segments = segments[2:]
        query = {name: value for name, _, value in (item.partition("=") for item in split.query.split("&") if item)}
        try:
            if part or segments[:1] != ["admin"]:
                self.sdk(method, part, segments, raw)
            else:
                self.admin(method, segments[1:], query, raw)
        except (ValueError, KeyError) as exc:
            self.send(400, {"error": f"bad request: {exc}"})

    def read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def send(self, status: int, body: Any) -> None:
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "*")
        self.send_header("Access-Control-Expose-Headers", "Date")
        if data:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def sdk(self, method: str, part: str, segments: list[str], raw: bytes) -> None:
        if method == "GET" and segments == ["all"]:
            self.stream(self.flags.subscribe())
        elif method == "GET" and len(segments) == 3 and segments[0] == "eval":
            self.stream(self.flags.subscribe(context_key(decode_context(segments[2]))))
        elif method == "REPORT" and len(segments) == 2 and segments[0] == "eval":
            self.stream(self.flags.subscribe(context_key(json.loads(raw))))
        elif method == "GET" and segments in (["sdk", "latest-all"], ["sdk", "latest-flags"]):
            everything = self.flags.all_configs()
            self.send(200, everything if segments[1] == "latest-all" else everything["flags"])
        elif method == "GET" and len(segments) == 5 and segments[:2] == ["sdk", "evalx"] \
                and segments[3] == "contexts":
            self.send(200, self.flags.evaluated(context_key(decode_context(segments[4]))))
        elif method in ("REPORT", "POST") and len(segments) == 4 \
                and segments[:2] == ["sdk", "evalx"] and segments[3] == "context":
            self.send(200, self.flags.evaluated(context_key(json.loads(raw))))
        elif method == "POST" and (segments[:1] == ["bulk"] or segments[:2] == ["events", "bulk"]):
            self.events(part, raw)
        elif method == "POST" and (segments[:1] == ["diagnostic"] or segments[:2] == ["events", "diagnostic"]):
            self.send(202, None)
        elif method == "GET" and len(segments) == 3 and segments[:2] == ["sdk", "goals"]:
            self.send(200, [])
        else:
            self.send(404, {"error": "not found"})

    def stream(self, stream: Frames) -> None:
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.flush()
        try:
            while True:
                try:
                    event, data = stream.get(timeout=HEARTBEAT_SECONDS)
                    frame = f"event: {event}\ndata: {json.dumps(data)}\n\n"
                except queue.Empty:
                    frame = ":\n\n"
                self.wfile.write(frame.encode())
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.flags.unsubscribe(stream)

    def events(self, part: str, raw: bytes) -> None:
        batch = json.loads(raw)
        for event in batch if isinstance(batch, list) else []:
            if not isinstance(event, dict) or event.get("kind") not in READ_KINDS:
                continue
            key = event.get("key")
            if isinstance(key, str) and key in self.flags.values:
                self.flags.record(key, event_user(event), part, event.get("value"))
        self.send(202, None)

    def admin(self, method: str, segments: list[str], query: dict[str, str], raw: bytes) -> None:
        if method == "GET" and segments == ["health"]:
            self.send(200, {"ok": True})
        elif method == "GET" and segments == ["mark"]:
            self.send(200, {"seq": self.flags.mark()})
        elif method == "GET" and segments == ["reads"]:
            self.send(200, self.flags.reads_since(int(query.get("since") or 0)))
        elif len(segments) == 4 and segments[0] == "flags" and segments[2] == "users":
            self.admin_user(method, segments[1], segments[3], raw)
        elif method == "GET" and segments == ["requests", "mark"]:
            self.send(200, {"seq": self.services.mark()})
        elif method == "GET" and segments == ["requests"]:
            self.send(200, self.services.since(int(query.get("since") or 0)))
        elif len(segments) == 3 and segments[0] == SERVICES and segments[2] == "answers":
            self.admin_answer(method, segments[1], raw)
        else:
            self.send(404, {"error": "not found"})

    def admin_answer(self, method: str, service: str, raw: bytes) -> None:
        told = json.loads(raw) if raw else {}
        if not self.services.known(service):
            self.send(404, {"error": f"no service {service}"})
        elif method == "PUT":
            before = self.services.tell(service, told["method"], told["path"], int(told.get("status", 200)), told.get("body"))
            self.send(200, {"before": before})
        elif method == "DELETE":
            self.services.forget(service, told["method"], told["path"])
            self.send(204, None)
        else:
            self.send(404, {"error": "not found"})

    def service(self, method: str, service: str, part: str, rest: str, query: str, raw: bytes) -> None:
        upstream = self.services.upstreams.get((service, part))
        if upstream is None:
            self.send(404, {"error": f"no service {service} for part {part}"})
            return
        self.services.record(service, part, method, rest, raw)
        told = self.services.told(service, method, rest)
        if told is not None:
            self.send(told[0], told[1])
            return
        try:
            status, headers, body = forward(upstream, method, rest + (f"?{query}" if query else ""), list(self.headers.items()), raw)
        except OSError as down:
            self.send(502, {"error": f"{upstream} cannot be reached: {down}"})
            return
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def admin_user(self, method: str, key: str, user: str, raw: bytes) -> None:
        if key not in self.flags.values:
            self.send(404, {"error": f"no flag {key}"})
        elif method == "PUT":
            value = json.loads(raw).get("value")
            if value not in self.flags.values[key]:
                self.send(400, {"error": f"{value!r} is not one of {self.flags.values[key]}"})
            else:
                self.send(200, {"before": self.flags.put(key, user, value)})
        elif method == "DELETE":
            self.flags.delete(key, user)
            self.send(204, None)
        elif method == "GET":
            self.send(200, {"value": self.flags.users[key].get(user),
                            "new_user": self.flags.new_user(key)})
        else:
            self.send(404, {"error": "not found"})


class StandIn(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], flags: Flags, services: Services | None = None) -> None:
        super().__init__(address, Handler)
        self.flags = flags
        self.services = services or Services([])


def make_server(definitions: list[dict[str, Any]], host: str = "127.0.0.1", port: int = 0,
                services: list[dict[str, Any]] | None = None) -> StandIn:
    return StandIn((host, port), Flags(definitions), Services(services or []))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m ostler.standin")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    arguments = parser.parse_args()
    server = make_server(json.loads(os.environ.get(FLAGS_ENV) or "[]"), arguments.host, arguments.port,
                         json.loads(os.environ.get(SERVICES_ENV) or "[]"))
    server.serve_forever()


if __name__ == "__main__":
    main()
