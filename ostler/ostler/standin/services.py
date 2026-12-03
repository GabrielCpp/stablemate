"""The HTTP services the stand-in stands in front of: the address each part of the app would call, the answers a play
told it, and every request that reached it."""

from __future__ import annotations

import http.client
import json
import ssl
import threading
from typing import Any
from urllib.parse import urlsplit

SERVICES_ENV = "STANDIN_SERVICES"
HOP_HEADERS = {"connection", "keep-alive", "transfer-encoding", "content-length", "host", "upgrade",
               "proxy-connection", "te", "trailer"}


class Services:
    """Per service and part, the upstream the stand-in forwards to. Per service, method and path, the answer told."""

    def __init__(self, definitions: list[dict[str, Any]]) -> None:
        self.lock = threading.Lock()
        self.upstreams = {(item["service"], item["part"]): str(item["upstream"]).rstrip("/") for item in definitions}
        self.answers: dict[tuple[str, str, str], tuple[int, Any]] = {}
        self.requests: list[dict[str, Any]] = []

    def known(self, service: str) -> bool:
        return any(name == service for name, _ in self.upstreams)

    def tell(self, service: str, method: str, path: str, status: int, body: Any) -> dict[str, Any] | None:
        with self.lock:
            before = self.answers.get((service, method.upper(), path))
            self.answers[(service, method.upper(), path)] = (status, body)
        return None if before is None else {"status": before[0], "body": before[1]}

    def forget(self, service: str, method: str, path: str) -> None:
        with self.lock:
            self.answers.pop((service, method.upper(), path), None)

    def told(self, service: str, method: str, path: str) -> tuple[int, Any] | None:
        with self.lock:
            return self.answers.get((service, method.upper(), path))

    def record(self, service: str, part: str, method: str, path: str, raw: bytes) -> None:
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = None
        with self.lock:
            self.requests.append({"seq": len(self.requests) + 1, "service": service, "part": part,
                                  "method": method, "path": path, "body": body})

    def mark(self) -> int:
        with self.lock:
            return len(self.requests)

    def since(self, since: int) -> list[dict[str, Any]]:
        with self.lock:
            return [request for request in self.requests if request["seq"] > since]


def forward(upstream: str, method: str, rest: str, headers: list[tuple[str, str]], raw: bytes,
            timeout: float = 30.0) -> tuple[int, list[tuple[str, str]], bytes]:
    """Sends the request on to the upstream, with the upstream's own host name, and returns its answer whole. A local
    service's certificate is its own, so the stand-in does not verify it."""
    target = urlsplit(upstream)
    if target.scheme == "https":
        connection: http.client.HTTPConnection = http.client.HTTPSConnection(
            target.netloc, timeout=timeout, context=ssl._create_unverified_context())
    else:
        connection = http.client.HTTPConnection(target.netloc, timeout=timeout)
    try:
        sent = {name: value for name, value in headers if name.lower() not in HOP_HEADERS}
        sent["Host"] = target.netloc
        connection.request(method, target.path.rstrip("/") + rest, body=raw or None, headers=sent)
        answer = connection.getresponse()
        body = answer.read()
        kept = [(name, value) for name, value in answer.getheaders() if name.lower() not in HOP_HEADERS]
        return answer.status, kept, body
    finally:
        connection.close()
