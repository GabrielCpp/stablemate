"""The gate hands a service the address the caller wrote, so a play sees what the service answers to it."""

from __future__ import annotations

import http.client
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ostler.servicebook.gate import Address, Door


class Echo(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        said = self.requestline.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(said)))
        self.end_headers()
        self.wfile.write(said)


@pytest.fixture
def gate() -> Iterator[Address]:
    with ThreadingHTTPServer(("127.0.0.1", 0), Echo) as service:
        route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
        with Address(route, Door(), "") as address:
            route["port"] = service.server_address[1]
            for server in (service, address):
                threading.Thread(target=server.serve_forever, daemon=True).start()
            yield address
            for server in (address, service):
                server.shutdown()


@pytest.mark.parametrize("target", ["//key", "/key/", "/a//b?c=//d", "/%2Fkey"])
def test_the_service_and_the_record_get_the_address_as_written(gate: Address, target: str) -> None:
    link = http.client.HTTPConnection("127.0.0.1", gate.server_address[1], timeout=5)
    link.request("GET", target)
    heard = link.getresponse().read().decode()
    link.close()
    assert heard == f"GET {target} HTTP/1.1"
    assert [call["path"] for call in gate.door.calls] == [target]
