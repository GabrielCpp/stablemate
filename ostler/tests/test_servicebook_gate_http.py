"""An HTTP call goes through the gate with each header told once."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from ostler.servicebook.gate import Address, Door


def test_a_body_length_told_in_lower_case_reaches_the_service_once() -> None:
    lengths: list[list[str]] = []

    class Kept(BaseHTTPRequestHandler):
        def do_PUT(self) -> None:
            lengths.append(self.headers.get_all("Content-Length") or [])
            self.rfile.read(5)
            self.send_response(204)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
    with HTTPServer(("127.0.0.1", 0), Kept) as service, Address(route, Door(), "") as gate:
        route["port"] = service.server_address[1]
        for server in (service, gate):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=5) as link:
            link.sendall(b"PUT /photo HTTP/1.1\r\nhost: app\r\ncontent-length: 5\r\n\r\nphoto")
            assert b" 204 " in link.recv(64)
        gate.shutdown()
        service.shutdown()
    assert lengths == [["5"]]
