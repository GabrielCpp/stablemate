"""The vectors kept for passages already embedded. A record is an encoder, the fingerprint of a passage's text and the
vector, so it names no entry, no checkout and no machine, and every corpus that holds the same text shares it."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from ostler._vendor.stablemate_core import base_cache

STORE_FOLDER = "ostler-vectors"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS records(
    encoder TEXT NOT NULL, fingerprint TEXT NOT NULL, vector BLOB NOT NULL,
    PRIMARY KEY(encoder, fingerprint)) WITHOUT ROWID;
"""
_BUSY_SECONDS = 30


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def store_path() -> Path:
    """Beside the index folder and outside it: the index is swept by age, and a vector costs far more to make again."""
    return base_cache.cache_root() / STORE_FOLDER / "vectors.sqlite"


class VectorStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @classmethod
    def open(cls, path: Path | None = None) -> VectorStore:
        target = path or store_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target, timeout=_BUSY_SECONDS)
        conn.executescript(_SCHEMA)
        return cls(conn)

    @classmethod
    def existing(cls, path: Path | None = None) -> VectorStore | None:
        """The store when a pass has written one, else None: a search never creates it."""
        target = path or store_path()
        return cls.open(target) if target.is_file() else None

    def close(self) -> None:
        self._conn.close()

    def holds(self, encoder: str) -> bool:
        return self._conn.execute("SELECT 1 FROM records WHERE encoder = ? LIMIT 1", (encoder,)).fetchone() is not None

    def vectors(self, encoder: str, fingerprints: Iterable[str]) -> dict[str, bytes]:
        """The vector of each fingerprint this encoder has embedded."""
        with self._conn:
            self._conn.execute("CREATE TEMP TABLE IF NOT EXISTS wanted(fingerprint TEXT PRIMARY KEY)")
            self._conn.execute("DELETE FROM wanted")
            self._conn.executemany("INSERT OR IGNORE INTO wanted(fingerprint) VALUES (?)", ((f,) for f in fingerprints))
        return dict(self._conn.execute(
            "SELECT fingerprint, vector FROM records WHERE encoder = ? AND fingerprint IN (SELECT fingerprint FROM wanted)",
            (encoder,),
        ))

    def keep(self, encoder: str, records: Iterable[tuple[str, bytes]]) -> None:
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO records(encoder, fingerprint, vector) VALUES (?, ?, ?)",
                ((encoder, mark, vector) for mark, vector in records),
            )
