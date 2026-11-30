"""A stand-in encoder for the hybrid search tests: a text's vector counts the words it holds of each of a few meanings."""

from __future__ import annotations

import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass, field

from ostler.hybrid.ranking import PASSAGE_BODY, passage
from ostler.hybrid.store import VectorStore, fingerprint
from ostler.textindex import TextIndex
from ostler.textrows import Row

MEANINGS = (
    ("refund", "reimburse", "reimbursed", "repay", "money"),
    ("login", "password", "credentials", "authenticate"),
    ("invoice", "bill", "billing", "charge"),
    ("delete", "remove", "erase", "purge"),
)


def vector(text: str) -> bytes:
    words = text.lower().replace("\n", " ").split()
    counts = [float(sum(words.count(word) for word in meaning)) for meaning in MEANINGS]
    length = math.sqrt(sum(c * c for c in counts)) or 1.0
    return struct.pack(f"<{len(counts)}f", *(c / length for c in counts))


@dataclass
class WordCountEncoder:
    identity: str = "word-count@1"
    asked: list[str] = field(default_factory=list)
    embedded: list[str] = field(default_factory=list)

    def passages(self, texts: Sequence[str]) -> list[bytes]:
        self.embedded.extend(texts)
        return [vector(text) for text in texts]

    def query(self, text: str) -> bytes:
        self.asked.append(text)
        return vector(text)


def row(name: str, body: str, *, path: str | None = None, root: str = "books", kind: str = "rule") -> Row:
    where = path or f"services.shop/{name}"
    return Row(root=root, type=kind, node=where, path=where, anchor="", heading="", title=name, slug=name, body=body,
               source="book:services.shop")


def embed(ti: TextIndex, store: VectorStore, encoder: WordCountEncoder) -> int:
    texts = [passage(entry) for entry in ti.entries(head=PASSAGE_BODY)]
    store.keep(encoder.identity, zip((fingerprint(text) for text in texts), (vector(text) for text in texts), strict=True))
    return len(texts)
