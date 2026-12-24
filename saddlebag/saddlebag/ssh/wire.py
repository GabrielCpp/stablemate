"""The byte forms the SSH agent protocol is made of."""

from __future__ import annotations


FAILURE = b"\x05"
SUCCESS = b"\x06"
EXTENSION = 27
ASK_SADDLEBAG = b"request@saddlebag"
CHANGES = ("set", "unset")


class WireError(ValueError):
    """The bytes are no SSH message."""


def u32(number: int) -> bytes:
    return number.to_bytes(4, "big")


def string(raw: bytes) -> bytes:
    """``raw`` behind its length."""
    return u32(len(raw)) + raw


def mpint(number: int) -> bytes:
    """A positive number as SSH writes it, with a zero in front when its top bit is set."""
    return string(number.to_bytes(number.bit_length() // 8 + 1, "big") if number else b"")


class Reader:
    """Takes the fields of one message in order."""

    def __init__(self, raw: bytes) -> None:
        self._raw = raw

    def take(self, size: int) -> bytes:
        if size > len(self._raw):
            raise WireError("the message ends early")
        head, self._raw = self._raw[:size], self._raw[size:]
        return head

    def u32(self) -> int:
        return int.from_bytes(self.take(4), "big")

    def string(self) -> bytes:
        return self.take(self.u32())
