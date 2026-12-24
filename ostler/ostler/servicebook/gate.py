"""The one door every address of a local stack goes through. It runs in a container with the standard library alone.

It forwards each call to the service behind the address, remembers who called what, and can cut a service off."""

from __future__ import annotations

import contextlib
import http.client
import json
import socket
import socketserver
import ssl
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

HOP = {"connection", "keep-alive", "transfer-encoding", "proxy-connection", "te", "trailer", "upgrade"}
CONTROL_PORT = 9
KEPT_BYTES = 65536
HTTP2 = b"PRI"
HTTP2_HELLO = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
SETTINGS = b"\x00\x00\x00\x04\x00\x00\x00\x00\x00"


class Door:
    """What every address shares: the calls seen, the services cut off and the connections still open to each."""

    def __init__(self, outside: str = "") -> None:
        self.outside = outside
        self.lock = threading.Lock()
        self.calls: list[dict[str, Any]] = []
        self.cut: set[str] = set()
        self.open: dict[str, set[socket.socket]] = {}

    def caller(self, host: str) -> str:
        """The name of the calling container, or nothing for a call from outside the stack.

        Such a call comes from the network's own address. No container answers to it, and asking its name waits on the machine's DNS server."""
        if host == self.outside:
            return ""
        try:
            return socket.gethostbyaddr(host)[0].split(".")[0]
        except OSError:
            return ""

    def saw(self, call: dict[str, Any]) -> None:
        with self.lock:
            self.calls.append({"seq": len(self.calls) + 1, **call})

    def hold(self, service: str, link: socket.socket) -> bool:
        with self.lock:
            if service in self.cut:
                return False
            self.open.setdefault(service, set()).add(link)
            return True

    def release(self, service: str, link: socket.socket) -> None:
        with self.lock:
            self.open.get(service, set()).discard(link)

    def cut_off(self, service: str) -> None:
        with self.lock:
            self.cut.add(service)
            links = list(self.open.pop(service, ()))
        for link in links:
            drop(link)

    def let_back(self, service: str) -> None:
        with self.lock:
            self.cut.discard(service)


def outside_address(routes: str) -> str:
    """The address of the network's gateway in the kernel's table of routes, which holds each address in little-endian hexadecimal."""
    rows = [line.split() for line in routes.splitlines()[1:]]
    gateway = next((row[2] for row in rows if row[1] == "00000000"), "")
    return socket.inet_ntoa(bytes.fromhex(gateway)[::-1]) if gateway else ""


def drop(link: socket.socket) -> None:
    try:
        link.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def carry(link: socket.socket, service: str, port: int) -> None:
    """Passes an HTTP/2 connection on byte for byte, which is how a gRPC call travels."""
    try:
        far = socket.create_connection((service, port), timeout=120)
    except OSError:
        return
    with far:
        far.settimeout(None)
        back = threading.Thread(target=pour, args=(far, link), daemon=True)
        back.start()
        pour(link, far)
        back.join()


def pour(source: socket.socket, target: socket.socket) -> None:
    try:
        while piece := source.recv(65536):
            target.sendall(piece)
    except OSError:
        pass
    drop(source)
    drop(target)


class Address(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, route: dict[str, Any], door: Door, certificate: str) -> None:
        self.route, self.door = route, door
        super().__init__(("0.0.0.0", route["port"]), Passing)
        self.context: ssl.SSLContext | None = None
        if route["scheme"] == "https":
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(f"{certificate}/cert.pem", f"{certificate}/key.pem")

    def finish_request(self, request: Any, client_address: Any) -> None:
        link = request
        if self.context:
            link = self.context.wrap_socket(request, server_side=True)
        service = self.route["service"]
        if not self.door.hold(service, link):
            drop(link)
            return
        try:
            if link is request and request.recv(len(HTTP2), socket.MSG_PEEK | socket.MSG_WAITALL) == HTTP2:
                carry(link, service, self.route["port"])
            else:
                super().finish_request(link, client_address)
        finally:
            self.door.release(service, link)
            drop(link)
            if link is not request:
                link.close()

    def handle_error(self, request: Any, client_address: Any) -> None:
        return


def kept(body: bytes | None, told: str | None) -> dict[str, str]:
    """The body of a call as the log keeps it: JSON of a readable size, and nothing else."""
    if not body or len(body) > KEPT_BYTES or "json" not in (told or "").lower():
        return {}
    try:
        return {"body": body.decode()}
    except UnicodeDecodeError:
        return {}


class Passing(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, format: str, *args: Any) -> None:
        return

    def __getattr__(self, name: str) -> Any:
        if name.startswith("do_"):
            return self.forward
        raise AttributeError(name)

    def target(self) -> str:
        return self.requestline.split()[1]

    def sent_body(self) -> bytes | None:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            return b"".join(self.chunks())
        length = self.headers.get("Content-Length")
        return self.rfile.read(int(length)) if length else None

    def chunks(self) -> Iterator[bytes]:
        while size := int(self.rfile.readline().split(b";")[0] or b"0", 16):
            yield self.rfile.read(size)
            self.rfile.readline()
        while self.rfile.readline().strip():
            pass

    def forward(self) -> None:
        server = cast(Address, self.server)
        route = server.route
        call = {
            "service": route["service"], "caller": server.door.caller(self.client_address[0]),
            "method": self.command, "path": self.target(),
        }
        body = self.sent_body()
        link = http.client.HTTPConnection(route["service"], route["port"], timeout=120)
        try:
            headers = {name: value for name, value in self.headers.items() if name.lower() not in {*HOP, "content-length"}}
            if route["scheme"] == "https":
                headers["X-Forwarded-Proto"] = "https"
            if body is not None:
                headers["Content-Length"] = str(len(body))
            link.connect()
            server.door.saw({**call, **kept(body, self.headers.get("Content-Type"))})
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                link.request(self.command, self.target(), body=body, headers=headers)
            answer = link.getresponse()
        except OSError:
            self.close_connection = True
            return
        self.pass_back(link, answer)

    def pass_back(self, link: http.client.HTTPConnection, answer: http.client.HTTPResponse) -> None:
        self.send_response_only(answer.status, answer.reason)
        for name, value in answer.getheaders():
            if name.lower() not in HOP:
                self.send_header(name, value)
        bare = self.command == "HEAD" or answer.status in (204, 304) or answer.status < 200
        counted = bare or answer.getheader("Content-Length") is not None
        if not counted:
            self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            while not bare and (piece := answer.read1(65536)):
                self.wfile.write(piece if counted else b"%x\r\n%s\r\n" % (len(piece), piece))
                self.wfile.flush()
            if not counted:
                self.wfile.write(b"0\r\n\r\n")
        except OSError:
            self.close_connection = True
        finally:
            link.close()


class Control(BaseHTTPRequestHandler):
    """What the play asks of the gate: cut a service, let it back, list the calls, and say whether one answers."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        door = cast(Controls, self.server).door
        _, what, *rest = self.path.split("/")
        told: Any = {"ok": True}
        if what == "calls":
            told = door.calls[int(rest[0]):]
        elif what == "cut":
            door.cut_off(rest[0])
        elif what == "restore":
            door.let_back(rest[0])
        elif what == "answers":
            told = {"ok": answers(rest[0], int(rest[1]))}
        text = json.dumps(told).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)


class Controls(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, door: Door) -> None:
        self.door = door
        super().__init__(("0.0.0.0", CONTROL_PORT), Control)


def answers(service: str, port: int) -> bool:
    link = http.client.HTTPConnection(service, port, timeout=2)
    try:
        link.request("GET", "/")
        link.getresponse().read(1)
    except (OSError, http.client.HTTPException):
        return answers_http2(service, port)
    finally:
        link.close()
    return True


def answers_http2(service: str, port: int) -> bool:
    try:
        with socket.create_connection((service, port), timeout=2) as link:
            link.sendall(HTTP2_HELLO + SETTINGS)
            return link.recv(len(SETTINGS), socket.MSG_WAITALL)[3:4] == SETTINGS[3:4]
    except OSError:
        return False


def main(folder: str) -> None:
    with open(f"{folder}/routes.json", encoding="utf-8") as file:
        routes = json.load(file)
    with open("/proc/net/route", encoding="ascii") as table:
        door = Door(outside_address(table.read()))
    servers: list[socketserver.BaseServer] = [Address(route, door, folder) for route in routes]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    Controls(door).serve_forever()


if __name__ == "__main__":
    main(sys.argv[1])
