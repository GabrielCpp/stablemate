from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from ostler.standin import server

from standin_client import call


class Upstream(ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), UpstreamHandler)
        self.seen: list[dict[str, Any]] = []


class UpstreamHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        self.answer()

    def do_POST(self) -> None:
        self.answer()

    def answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        cast_server = self.server
        assert isinstance(cast_server, Upstream)
        cast_server.seen.append({"method": self.command, "path": self.path, "host": self.headers.get("Host"), "body": raw})
        data = json.dumps({"keys": [{"kid": "k1"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Upstream", "yes")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def serve(instance: ThreadingHTTPServer) -> threading.Thread:
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    return thread


@pytest.fixture
def upstream() -> Iterator[Upstream]:
    instance = Upstream()
    thread = serve(instance)
    yield instance
    instance.shutdown()
    instance.server_close()
    thread.join()


@pytest.fixture
def standin(upstream: Upstream) -> Iterator[int]:
    address = f"http://127.0.0.1:{upstream.server_address[1]}/tenant"
    instance = server.make_server([], services=[{"service": "sign-in", "part": "api", "upstream": address}])
    thread = serve(instance)
    yield instance.server_address[1]
    instance.shutdown()
    instance.server_close()
    thread.join()


def test_a_request_with_no_told_answer_goes_on_to_the_upstream_under_its_own_host_name(standin: int, upstream: Upstream) -> None:
    status, headers, body = call(standin, "GET", "/services/sign-in/parts/api/.well-known/jwks.json?x=1")
    assert (status, body, headers["x-upstream"]) == (200, {"keys": [{"kid": "k1"}]}, "yes")
    assert upstream.seen == [{"method": "GET", "path": "/tenant/.well-known/jwks.json?x=1",
                              "host": f"127.0.0.1:{upstream.server_address[1]}", "body": b""}]


def test_each_request_is_recorded_with_its_part_path_and_body_after_the_mark(standin: int) -> None:
    call(standin, "GET", "/services/sign-in/parts/api/.well-known/jwks.json")
    mark = call(standin, "GET", "/admin/requests/mark")[2]["seq"]
    call(standin, "POST", "/services/sign-in/parts/api/oauth/token", {"grant_type": "password"})
    assert call(standin, "GET", f"/admin/requests?since={mark}")[2] == [
        {"seq": 2, "service": "sign-in", "part": "api", "method": "POST", "path": "/oauth/token",
         "body": {"grant_type": "password"}}]


def test_a_told_answer_is_served_in_place_of_the_upstream_until_it_is_forgotten(standin: int, upstream: Upstream) -> None:
    told = {"method": "GET", "path": "/.well-known/jwks.json", "status": 503, "body": {"error": "down"}}
    assert call(standin, "PUT", "/admin/services/sign-in/answers", told)[::2] == (200, {"before": None})
    assert call(standin, "GET", "/services/sign-in/parts/api/.well-known/jwks.json")[::2] == (503, {"error": "down"})
    assert upstream.seen == []
    again = {**told, "status": 500}
    assert call(standin, "PUT", "/admin/services/sign-in/answers", again)[2] == {"before": {"status": 503, "body": {"error": "down"}}}
    assert call(standin, "DELETE", "/admin/services/sign-in/answers", {"method": "GET", "path": "/.well-known/jwks.json"})[0] == 204
    assert call(standin, "GET", "/services/sign-in/parts/api/.well-known/jwks.json")[0] == 200
    assert len(upstream.seen) == 1


def test_a_service_or_part_the_stand_in_was_not_given_is_not_found(standin: int) -> None:
    assert call(standin, "PUT", "/admin/services/billing/answers", {"method": "GET", "path": "/", "status": 500})[0] == 404
    assert call(standin, "GET", "/services/sign-in/parts/web/.well-known/jwks.json")[0] == 404
    assert call(standin, "GET", "/admin/requests")[2] == []


def test_an_upstream_that_cannot_be_reached_answers_502_and_the_request_is_still_recorded() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed = probe.getsockname()[1]
    instance = server.make_server([], services=[{"service": "sign-in", "part": "api", "upstream": f"http://127.0.0.1:{closed}"}])
    thread = serve(instance)
    try:
        port = instance.server_address[1]
        assert call(port, "GET", "/services/sign-in/parts/api/.well-known/jwks.json")[0] == 502
        assert [r["path"] for r in call(port, "GET", "/admin/requests")[2]] == ["/.well-known/jwks.json"]
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join()
