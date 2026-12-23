"""The ranking by meaning: the text an entry is embedded as, the text a query is embedded as, and nearness."""

from __future__ import annotations

from collections.abc import Sequence

from ostler.textindex import Entry
from ostler.textstore import name_words

PASSAGE_BODY = 1000
DEPTH = 50


def passage(entry: Entry) -> str:
    """An entry's names, the words inside them, then the head of its text."""
    names = " ".join(dict.fromkeys(name for name in (entry.title, entry.heading, entry.slug) if name))
    return f"{names} {name_words(entry.heading, entry.title, entry.slug)}\n{entry.head}"


def question(q: str) -> str:
    return f"{q} {name_words(q)}".strip()


def nearest(query: bytes, vectors: Sequence[bytes]) -> list[int]:
    """The positions of the vectors, nearest the query first."""
    import numpy as np

    width = len(query) // 4
    matrix = np.frombuffer(b"".join(vectors), dtype="<f4").reshape(len(vectors), width)
    return np.argsort(-(matrix @ np.frombuffer(query, dtype="<f4")), kind="stable").tolist()
