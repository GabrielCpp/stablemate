"""The encoder a ranking by meaning asks for. A vector is the bytes of unit-length little-endian float32 numbers,
which is also what a record keeps."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class Encoder(Protocol):
    @property
    def identity(self) -> str:
        """What made the vectors: two encoders with one identity give the same vector for the same text."""
        ...

    def passages(self, texts: Sequence[str]) -> list[bytes]: ...

    def query(self, text: str) -> bytes: ...
