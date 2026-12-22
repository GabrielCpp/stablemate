"""A gRPC call goes through the gate whole, and stops when its service is cut."""

from __future__ import annotations

import contextlib
import socket
import threading
from collections.abc import Iterator

import pytest

from ostler.servicebook.gate import Address, Door, answers

HELLO = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
SETTINGS = b"\x00\x00\x00\x04\x00\x00\x00\x00\x00"


def speak(link: socket.socket) -> None:
    with link, contextlib.suppress(OSError):
        link.sendall(SETTINGS)
        if link.recv(len(HELLO), socket.MSG_WAITALL) != HELLO:
            return
        while said := link.recv(1024):
            link.sendall(said)


def serve(listening: socket.socket) -> None:
    while True:
        try:
            link, _ = listening.accept()
        except OSError:
            return
        threading.Thread(target=speak, args=(link,), daemon=True).start()


@pytest.fixture
def service() -> Iterator[int]:
    with socket.create_server(("127.0.0.1", 0)) as listening:
        threading.Thread(target=serve, args=(listening,), daemon=True).start()
        yield listening.getsockname()[1]
        listening.shutdown(socket.SHUT_RDWR)


@pytest.fixture
def gate(service: int) -> Iterator[Address]:
    route = {"service": "127.0.0.1", "port": 0, "scheme": "http"}
    address = Address(route, Door(), "")
    route["port"] = service
    threading.Thread(target=address.serve_forever, daemon=True).start()
    yield address
    address.shutdown()
    address.server_close()


def call(gate: Address) -> socket.socket:
    link = socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=5)
    link.sendall(HELLO + b"ask")
    return link


def test_a_grpc_call_reaches_the_service_and_its_answer_comes_back(gate: Address) -> None:
    with call(gate) as link:
        wanted = len(SETTINGS) + 3
        heard = b""
        while len(heard) < wanted and (piece := link.recv(wanted)):
            heard += piece
    assert heard == SETTINGS + b"ask"


def test_a_grpc_call_ends_when_its_service_is_cut_and_the_next_is_refused(gate: Address) -> None:
    with call(gate) as link:
        assert link.recv(1)
        gate.door.cut_off("127.0.0.1")
        while link.recv(1024):
            pass
    with socket.create_connection(("127.0.0.1", gate.server_address[1]), timeout=5) as refused:
        assert refused.recv(1) == b""


def test_a_service_that_speaks_only_grpc_answers(service: int) -> None:
    assert answers("127.0.0.1", service)


def test_a_port_nobody_listens_on_does_not_answer() -> None:
    with socket.create_server(("127.0.0.1", 0)) as listening:
        port = listening.getsockname()[1]
    assert not answers("127.0.0.1", port)
