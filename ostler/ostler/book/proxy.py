"""A recording reverse proxy: it stands where an app sends its requests, forwards every byte to the service the
request is for, and keeps each HTTP/1.1 exchange it saw go by. A phone sees no request of its own, so a book reads
the app's own call, and the answer it got, from here. A plain HTTP target needs no certificate and no change to the
app.

A reader waits on a condition the proxy signals when an exchange completes. No wait is on a clock."""

from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from ostler.book.errors import BookError
from ostler.book.framed import Message, Stream


@dataclass
class Exchange:
    """One request and the answer it got. `framed` is False when the body could not be framed, and `body` then holds
    the bytes as they crossed the proxy. `request` is the request itself, with its headers and its body."""

    seq: int
    method: str
    url: str
    status: int
    headers: list[tuple[str, str]]
    body: bytes
    framed: bool = True
    request: Message | None = None

    def header(self, name: str) -> str:
        return next((value for key, value in self.headers if key.lower() == name.lower()), "")

    def json(self) -> Any:
        return json.loads(self.body)


class Recording:
    """The exchanges seen, in order, and the condition a reader waits on."""

    def __init__(self) -> None:
        self.exchanges: list[Exchange] = []
        self.landed = threading.Condition()

    def add(self, answer: Message) -> None:
        method, url = answer.request.asked if answer.request else ("", "")
        with self.landed:
            parts = answer.head.first.split()
            status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            self.exchanges.append(Exchange(len(self.exchanges), method, url, status, answer.head.headers, answer.body, answer.framed, answer.request))
            self.landed.notify_all()

    def lose(self, request: Message) -> None:
        """Takes note of a request whose connection the service closed with no answer. A plain recording keeps none."""

    def mark(self) -> int:
        """The sequence number the next exchange will get."""
        with self.landed:
            return len(self.exchanges)

    def since(self, mark: int) -> list[Exchange]:
        with self.landed:
            return list(self.exchanges[mark:])

    def first(self, mark: int, wanted: Callable[[Exchange], bool]) -> Exchange | None:
        with self.landed:
            return next((seen for seen in self.exchanges[mark:] if wanted(seen)), None)

    def last(self, mark: int, wanted: Callable[[Exchange], bool]) -> Exchange | None:
        """The latest exchange before `mark` that `wanted` accepts."""
        with self.landed:
            return next((seen for seen in reversed(self.exchanges[:mark]) if wanted(seen)), None)

    def wait(self, mark: int, wanted: Callable[[Exchange], bool], timeout: float | None = None) -> Exchange | None:
        """The first exchange from `mark` on that `wanted` accepts, once it has landed. None when `timeout` seconds
        pass first, or at once for 0."""
        found: list[Exchange] = []

        def landed() -> bool:
            seen = next((one for one in self.exchanges[mark:] if wanted(one)), None)
            if seen is not None:
                found.append(seen)
            return seen is not None

        with self.landed:
            self.landed.wait_for(landed, timeout)
        return found[0] if found else None


def holder_of(port: int) -> str:
    """The process that listens on `port`, as `ss` names it, or ''."""
    ss = shutil.which("ss")
    if ss is None:
        return ""
    try:
        listing = subprocess.run([ss, "-ltnpH", f"sport = :{port}"], capture_output=True, text=True, check=False).stdout
    except OSError:
        return ""
    found = re.search(r'users:\(\("([^"]+)",pid=(\d+)', listing)
    return f"{found.group(1)} (pid {found.group(2)})" if found else ""


@dataclass
class Proxy:
    """Listens on `port` of this host, or on a free one for 0, and forwards to `target`, a `(host, port)` pair."""

    port: int
    target: tuple[str, int]
    recording: Recording = field(default_factory=Recording)
    server: socket.socket | None = None
    closing: threading.Event = field(default_factory=threading.Event)
    live: set[socket.socket] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)
    thread: threading.Thread | None = None
    unplugged: threading.Event = field(default_factory=threading.Event)

    def start(self) -> "Proxy":
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", self.port))
        except OSError as refused:
            listener.close()
            held = holder_of(self.port)
            by = f" by {held}" if held else ""
            raise BookError(f"the port {self.port} the app sends its requests to is already held{by}: {refused}") from None
        listener.listen(64)
        self.port = listener.getsockname()[1]
        self.server = listener
        self.thread = threading.Thread(target=self.accept, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        self.closing.set()
        if self.server is not None:
            try:
                self.server.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.server.close()
        self.drop()
        if self.thread is not None:
            self.thread.join()

    def drop(self) -> None:
        with self.lock:
            for held in list(self.live):
                try:
                    held.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                held.close()
            self.live.clear()

    def unplug(self, off: bool) -> None:
        """Cuts the app off from the service, or lets it through again. A request sent meanwhile gets no answer."""
        if off:
            self.unplugged.set()
            self.drop()
        else:
            self.unplugged.clear()

    def turn_away(self, client: socket.socket) -> None:
        """Reads what the app asks over a cut line, notes it as lost and hangs up."""
        with self.lock:
            self.live.add(client)
        requests, asked = Stream(False), list[Message]()
        while not asked:
            try:
                data = client.recv(65536)
            except OSError:
                break
            if not data:
                break
            asked = requests.feed(data)
        for request in asked:
            self.recording.lose(request)
        with self.lock:
            self.live.discard(client)
        client.close()

    def accept(self) -> None:
        assert self.server is not None
        while not self.closing.is_set():
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(client,), daemon=True).start()

    def serve(self, client: socket.socket) -> None:
        if self.unplugged.is_set():
            self.turn_away(client)
            return
        try:
            upstream = socket.create_connection(self.target)
        except OSError:
            client.close()
            return
        with self.lock:
            self.live.update((client, upstream))
        asked: deque[Message] = deque()
        requests = Stream(False)
        answers = Stream(True, lambda: asked.popleft() if asked else None)

        def forward_requests(data: bytes) -> None:
            asked.extend(requests.feed(data))

        def forward_answers(data: bytes) -> None:
            self.answered(answers.feed(data))

        up = threading.Thread(target=self.pump, args=(client, upstream, forward_requests, lambda: requests.finish()), daemon=True)
        up.start()
        self.pump(upstream, client, forward_answers, lambda: self.answered(answers.finish()))
        waited = up.is_alive()
        up.join()
        for request in asked if waited else ():
            self.recording.lose(request)
        for held in (client, upstream):
            with self.lock:
                self.live.discard(held)
            held.close()

    def answered(self, messages: list[Message]) -> None:
        for message in messages:
            self.recording.add(message)

    def pump(self, source: socket.socket, sink: socket.socket, observe: Callable[[bytes], Any], ended: Callable[[], Any]) -> None:
        while True:
            try:
                data = source.recv(65536)
            except OSError:
                data = b""
            if not data:
                break
            observe(data)
            try:
                sink.sendall(data)
            except OSError:
                break
        ended()
        try:
            sink.shutdown(socket.SHUT_WR)
        except OSError:
            pass
