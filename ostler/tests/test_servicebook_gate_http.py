"""An HTTP call goes through the gate with each header told once."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from ostler.servicebook.gate import KEPT_BYTES, Address, Door, kept


def test_a_body_length_told_in_lower_case_reaches_the_service_once() -> None:
    lengths: list[list[str]] = []
    door = Door()

    class Kept(BaseHTTPRequestHandler):
        def do_PUT(self) -> None:
            lengths.append(self.headers.get_all("Content-Length") or [])
            self.rfile.read(5)
            self.send_response(204)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
    with HTTPServer(("127.0.0.1", 0), Kept) as service, Address(route, door, "") as gate:
        route["port"] = service.server_address[1]
        for server in (service, gate):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=5) as link:
            link.sendall(b"PUT /photo HTTP/1.1\r\nhost: app\r\ncontent-type: application/json\r\ncontent-length: 5\r\n\r\n[\"a\"]")
            assert b" 204 " in link.recv(64)
        gate.shutdown()
        service.shutdown()
    assert lengths == [["5"]]


def test_an_answer_given_before_the_whole_body_is_read_reaches_the_caller() -> None:
    door = Door()

    def refuse(listening: socket.socket) -> None:
        link, _ = listening.accept()
        with link:
            link.recv(1024)
            link.sendall(b"HTTP/1.1 413 Too Large\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")

    with socket.create_server(("127.0.0.1", 0)) as listening:
        route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
        with Address(route, door, "") as gate:
            route["port"] = listening.getsockname()[1]
            threading.Thread(target=refuse, args=(listening,), daemon=True).start()
            threading.Thread(target=gate.serve_forever, daemon=True).start()
            body = b"1" * (8 << 20)
            with socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=10) as link:
                link.sendall(b"POST /reports HTTP/1.1\r\nhost: app\r\ncontent-length: %d\r\n\r\n" % len(body) + body)
                assert b" 413 " in link.recv(64)
            gate.shutdown()


def test_a_call_its_service_never_answers_is_among_the_calls_seen() -> None:
    door = Door()
    with socket.create_server(("127.0.0.1", 0)) as listening:
        route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
        with Address(route, door, "") as gate:
            route["port"] = listening.getsockname()[1]
            threading.Thread(target=gate.serve_forever, daemon=True).start()
            with socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=5) as link:
                link.sendall(b"POST /moves HTTP/1.1\r\nhost: app\r\ncontent-type: application/json\r\ncontent-length: 2\r\n\r\n{}")
                silent, _ = listening.accept()
                with silent:
                    assert silent.recv(64).startswith(b"POST /moves")
                    seen = [(each["method"], each["path"], each["body"]) for each in door.calls]
            gate.shutdown()
    assert seen == [("POST", "/moves", "{}")]


@pytest.mark.parametrize(("body", "told", "held"), [
    (b'{"a": 1}', "application/problem+json; charset=utf-8", {"body": '{"a": 1}'}),
    (b"photo", "image/png", {}),
    (b"[" + b"1" * KEPT_BYTES, "application/json", {}),
    (b"\xff", "application/json", {}),
    (None, "application/json", {}),
    (b"{}", None, {}),
])
def test_the_gate_keeps_a_json_body_of_a_readable_size(body: bytes | None, told: str | None, held: dict[str, str]) -> None:
    assert kept(body, told) == held
