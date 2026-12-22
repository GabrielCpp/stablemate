"""HTTP/1.1 messages read off a connection as their bytes arrive."""

from __future__ import annotations

import gzip
import zlib
from dataclasses import dataclass
from typing import Callable

HEAD_END = b"\r\n\r\n"
NO_BODY = {204, 304}


@dataclass
class Head:
    first: str
    headers: list[tuple[str, str]]

    def header(self, name: str) -> str:
        return next((value for key, value in self.headers if key.lower() == name.lower()), "")


@dataclass
class Message:
    head: Head
    body: bytes
    framed: bool
    request: Message | None = None

    @property
    def asked(self) -> tuple[str, str]:
        """The method and the target a request names, or two empty texts for a head that is no request."""
        parts = self.head.first.split()
        return parts[0] if parts else "", parts[1] if len(parts) > 1 else ""


def split_head(data: bytes) -> tuple[Head, int] | None:
    end = data.find(HEAD_END)
    if end < 0:
        return None
    lines = data[:end].decode("latin-1").split("\r\n")
    headers = [(key.strip(), value.strip()) for key, _, value in (line.partition(":") for line in lines[1:])]
    return Head(lines[0], headers), end + len(HEAD_END)


def unchunk(data: bytes) -> tuple[bytes, int] | None:
    """The decoded body of a chunked message at the start of `data` and the bytes it took, None while it is incomplete,
    ValueError when it is not chunked."""
    at = 0
    body = b""
    while True:
        line_end = data.find(b"\r\n", at)
        if line_end < 0:
            return None
        size_text = data[at:line_end].split(b";")[0].strip()
        try:
            size = int(size_text, 16)
        except ValueError:
            raise ValueError(f"bad chunk size {size_text!r}") from None
        at = line_end + 2
        if size == 0:
            while True:
                line_end = data.find(b"\r\n", at)
                if line_end < 0:
                    return None
                if line_end == at:
                    return body, at + 2
                at = line_end + 2
        if len(data) < at + size + 2:
            return None
        body += data[at:at + size]
        at += size + 2


def decoded(head: Head, body: bytes) -> bytes:
    coding = head.header("content-encoding").lower()
    try:
        if coding == "gzip":
            return gzip.decompress(body)
        if coding == "deflate":
            return zlib.decompress(body)
    except (OSError, zlib.error):
        return body
    return body


class Stream:
    """The messages of one direction of one connection, framed as the bytes arrive. `takes` gives the
    request an answer is for, so a stream of answers knows that a HEAD answer has no body."""

    def __init__(self, answers: bool, takes: Callable[[], Message | None] | None = None):
        self.answers = answers
        self.takes = takes
        self.buffer = b""
        self.head: Head | None = None
        self.method = ""
        self.request: Message | None = None
        self.raw = False
        self.messages: list[Message] = []

    def feed(self, data: bytes) -> list[Message]:
        self.buffer += data
        self.messages = []
        while self.buffer and not self.raw and self.step():
            pass
        return self.messages

    def finish(self) -> list[Message]:
        """The connection ended on this side: a body that runs to the end is complete."""
        self.messages = []
        if self.head is not None and self.until_close():
            self.emit(self.head, self.buffer, True)
        elif self.head is not None:
            self.emit(self.head, self.buffer, False)
        self.head = None
        self.buffer = b""
        return self.messages

    def until_close(self) -> bool:
        assert self.head is not None
        return self.answers and not self.head.header("content-length") and "chunked" not in self.head.header("transfer-encoding").lower()

    def emit(self, head: Head, body: bytes, framed: bool) -> None:
        self.messages.append(Message(head, body if not framed else decoded(head, body), framed, self.request))

    def step(self) -> bool:
        if self.head is None:
            found = split_head(self.buffer)
            if found is None:
                return False
            self.head, used = found
            self.buffer = self.buffer[used:]
            parts = self.head.first.split()
            status = int(parts[1]) if self.answers and len(parts) > 1 and parts[1].isdigit() else 0
            if self.answers and 100 <= status < 200 and status != 101:
                self.head = None
                return True
            if self.answers and self.takes is not None:
                self.request = self.takes()
                self.method = self.request.asked[0] if self.request else ""
            if status == 101:
                self.emit(self.head, b"", False)
                self.head = None
                self.raw = True
                return False
        head = self.head
        assert head is not None
        parts = head.first.split()
        status = int(parts[1]) if self.answers and len(parts) > 1 and parts[1].isdigit() else 0
        if self.answers and (self.method == "HEAD" or status in NO_BODY):
            self.emit(head, b"", True)
            self.head = None
            return True
        if "chunked" in head.header("transfer-encoding").lower():
            try:
                found_body = unchunk(self.buffer)
            except ValueError:
                self.emit(head, self.buffer, False)
                self.head = None
                self.raw = True
                return False
            if found_body is None:
                return False
            body, used = found_body
            self.buffer = self.buffer[used:]
            self.emit(head, body, True)
            self.head = None
            return True
        length = head.header("content-length")
        if length:
            if not length.isdigit():
                self.emit(head, self.buffer, False)
                self.head = None
                self.raw = True
                return False
            size = int(length)
            if len(self.buffer) < size:
                return False
            body, self.buffer = self.buffer[:size], self.buffer[size:]
            self.emit(head, body, True)
            self.head = None
            return True
        if self.answers:
            return False
        self.emit(head, b"", True)
        self.head = None
        return True
