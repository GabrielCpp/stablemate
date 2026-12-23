"""The file behind the text index: how it is opened, how rows go in, and how it is brought up to date while others search it."""

from __future__ import annotations

import contextlib
import os
import re
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from itertools import batched, groupby
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler import index
from ostler.textrows import BOOK_SOURCE, Play, Row, book_plays, book_rows, book_texts, document_rows
from ostler.textsources import BOOKS, Document, documents, locate

if TYPE_CHECKING:
    from ostler.model import Graph

Notice = Callable[[str], None]

FORMAT = "behaviours-1"
WAIT_S = 30.0
BATCH = 32

HISTORY = ("epics", "specs", "register")
RECORD_ROOTS = ("milestones", *HISTORY)
BEHAVIOURS = "sections"
TABLES = (BEHAVIOURS, *(f"sections_{root}" for root in RECORD_ROOTS))

_SCHEMA = """
CREATE TABLE files(
    path TEXT PRIMARY KEY, root TEXT NOT NULL, epoch TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL);
CREATE TABLE filled(root TEXT PRIMARY KEY);
CREATE TABLE plays(use_case TEXT NOT NULL, scenario TEXT NOT NULL, steps TEXT NOT NULL, source TEXT NOT NULL);
""" + "".join(f"""
CREATE VIRTUAL TABLE {table} USING fts5(
    root UNINDEXED, type UNINDEXED, node UNINDEXED, path UNINDEXED, anchor UNINDEXED,
    heading, title, slug, body, source UNINDEXED, context UNINDEXED, words, tokenize='porter unicode61');
""" for table in TABLES)

_NAME_RE = re.compile(r"[^\W_]+")
_HUMP_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


@dataclass(frozen=True)
class RefreshReport:
    files: int
    sections: int
    indexed: int
    removed: int
    dir: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "files": self.files,
            "sections": self.sections,
            "indexed": self.indexed,
            "removed": self.removed,
            "dir": self.dir,
        }


@dataclass(frozen=True)
class _Known:
    root: str
    epoch: str
    sha: str
    stamp: tuple[int, int]


@dataclass(frozen=True)
class _Read:
    """What one source holds now, ready to take the place of what the index holds of it."""

    source: str
    root: str
    sha: str
    stamp: tuple[int, int]
    rows: list[Row]
    plays: list[Play]


def name_words(*names: str) -> str:
    """The words inside each CamelCase name, which the tokenizer reads as one word: `RefundOrder` gives `Refund Order`."""
    words: dict[str, None] = {}
    for name in names:
        for token in _NAME_RE.findall(name):
            parts = _HUMP_RE.split(token)
            if len(parts) > 1:
                words.update(dict.fromkeys(parts))
    return " ".join(words)


def table_of(root: str) -> str:
    """Where the rows of a root stand. A score weighs a word by how rare it is in its table, so each kind of plan record
    stands apart and cannot move the score of a page that says how the product behaves."""
    return f"sections_{root}" if root in RECORD_ROOTS else BEHAVIOURS


def path_of(store: index.IndexStore, graph: Graph) -> Path:
    digest = index.content_sha(str(graph.root.resolve()).encode("utf-8"))[:16]
    return store.directory / "textindex" / f"{digest}.{FORMAT}.sqlite"


def memory() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.executescript(_SCHEMA)
    return conn


def connect(target: Path) -> sqlite3.Connection:
    """The index at `target`. A reader sees the last committed rows and waits for no writer."""
    if not target.exists():
        _create(target)
    conn = sqlite3.connect(target, timeout=WAIT_S, isolation_level=None)
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _create(target: Path) -> None:
    """Lay an empty index in place whole, so a second process never opens one half made."""
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(f"{target.name}.{os.getpid()}.draft")
    discard(draft)
    conn = sqlite3.connect(draft, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(_SCHEMA)
    finally:
        conn.close()
    try:
        with contextlib.suppress(FileExistsError):
            os.link(draft, target)
    finally:
        discard(draft)


def discard(target: Path) -> None:
    for name in (target.name, f"{target.name}-wal", f"{target.name}-shm"):
        target.with_name(name).unlink(missing_ok=True)


@contextlib.contextmanager
def _writing(conn: sqlite3.Connection) -> Iterator[None]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def insert(conn: sqlite3.Connection, rows: Sequence[Row], first: int = 1) -> None:
    for table, group in groupby(enumerate(rows, first), key=lambda numbered: table_of(numbered[1].root)):
        conn.executemany(
            f"INSERT INTO {table}(rowid, root, type, node, path, anchor, heading, title, slug, body, source, context, words)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ((at, row.root, row.type, row.node, row.path, row.anchor, row.heading, row.title, row.slug, row.body,
              row.source, row.context, name_words(row.heading, row.title, row.slug)) for at, row in group),
        )


def _drop(conn: sqlite3.Connection, source: str) -> None:
    held = conn.execute("SELECT root, first, last FROM files WHERE path = ?", (source,)).fetchone()
    if held is None:
        return
    conn.execute(f"DELETE FROM {table_of(held[0])} WHERE rowid BETWEEN ? AND ?", held[1:])
    conn.execute("DELETE FROM plays WHERE source = ?", (source,))
    conn.execute("DELETE FROM files WHERE path = ?", (source,))


def _replace(conn: sqlite3.Connection, read: _Read, epoch: str) -> None:
    _drop(conn, read.source)
    first = conn.execute("SELECT coalesce(max(last), 0) + 1 FROM files").fetchone()[0]
    insert(conn, read.rows, first)
    conn.executemany("INSERT INTO plays(use_case, scenario, steps, source) VALUES (?, ?, ?, ?)",
                     ((play.use_case, play.scenario, play.steps, read.source) for play in read.plays))
    conn.execute(
        "INSERT INTO files(path, root, epoch, sha, size, mtime_ns, first, last) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (read.source, read.root, epoch, read.sha, *read.stamp, first, first + len(read.rows) - 1),
    )


def _known(conn: sqlite3.Connection) -> dict[str, _Known]:
    return {r[0]: _Known(r[1], r[2], r[3], (r[4], r[5]))
            for r in conn.execute("SELECT path, root, epoch, sha, size, mtime_ns FROM files")}


def filled(conn: sqlite3.Connection, reading: set[str]) -> bool:
    """Whether every root named here has been read whole at least once."""
    return reading <= {row[0] for row in conn.execute("SELECT root FROM filled")}


def refresh(conn: sqlite3.Connection, graph: Graph, reading: set[str], epoch: str, where: str, notice: Notice) -> RefreshReport:
    """Bring the roots named here up to date. Files are read outside the write lock and written a few at a time, so
    several refreshes share the work and one that is killed keeps what it wrote."""
    docs = {doc.name or locate(graph, doc.path)[1]: doc for doc in documents(graph, reading, notice)}
    indexed = _refresh_documents(conn, graph, docs, epoch)
    present = set(docs)
    if BOOKS in reading:
        indexed += _refresh_books(conn, graph, present, epoch, notice)
    gone = [path for path, old in _known(conn).items() if path not in present and old.root in reading]
    if gone or not filled(conn, reading):
        with _writing(conn):
            for source in gone:
                _drop(conn, source)
            conn.executemany("INSERT OR IGNORE INTO filled(root) VALUES (?)", ((root,) for root in reading))
    total = conn.execute("SELECT coalesce(sum(last - first + 1), 0) FROM files").fetchone()[0]
    return RefreshReport(files=len(present), sections=total, indexed=indexed, removed=len(gone), dir=where)


def _refresh_documents(conn: sqlite3.Connection, graph: Graph, docs: dict[str, Document], epoch: str) -> int:
    known = _known(conn)
    changed: list[tuple[str, tuple[int, int]]] = []
    for source, doc in docs.items():
        stat = doc.path.stat()
        stamp = (stat.st_size, stat.st_mtime_ns)
        old = known.get(source)
        if old is None or (old.stamp, old.root, old.epoch) != (stamp, doc.root, epoch):
            changed.append((source, stamp))
    turn = os.getpid() % len(changed) if len(changed) > BATCH else 0
    indexed = 0
    for batch in batched([*changed[turn:], *changed[:turn]], BATCH):
        known = _known(conn)
        read: list[_Read] = []
        touched: list[tuple[int, int, str]] = []
        for source, stamp in batch:
            doc, old = docs[source], known.get(source)
            sha = index.content_sha(doc.path.read_bytes())
            if old is None or (old.sha, old.root, old.epoch) != (sha, doc.root, epoch):
                read.append(_Read(source, doc.root, sha, stamp, document_rows(graph, doc), []))
            elif old.stamp != stamp:
                touched.append((*stamp, source))
        if read or touched:
            with _writing(conn):
                for each in read:
                    _replace(conn, each, epoch)
                conn.executemany("UPDATE files SET size = ?, mtime_ns = ? WHERE path = ?", touched)
        indexed += len(read)
    return indexed


def _refresh_books(conn: sqlite3.Connection, graph: Graph, present: set[str], epoch: str, notice: Notice) -> int:
    """Index each service book from the text `ostler book index` keeps in the user cache; a book that fails to load keeps its old rows."""
    from ostler.book.index import parse

    known = _known(conn)
    indexed = 0
    for name, text in book_texts(graph, notice):
        source = f"{BOOK_SOURCE}{name}"
        present.add(source)
        if text is None:
            continue
        sha = index.content_sha(text.encode("utf-8"))
        old = known.get(source)
        if old is not None and (old.sha, old.epoch) == (sha, epoch):
            continue
        entries = parse(text)
        with _writing(conn):
            _replace(conn, _Read(source, BOOKS, sha, (len(text), 0), book_rows(name, entries), book_plays(name, entries)), epoch)
        indexed += 1
    return indexed
