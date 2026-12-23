"""Ranked full-text search over the rows `textrows` reads: the document roots, the service books, the pages and the docs."""

from __future__ import annotations

import heapq
import sqlite3
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ostler import index, textquery, textstore
from ostler._vendor.stablemate_core import books
from ostler.textrows import BOOK_KINDS, BOOK_SOURCE, Play, Row
from ostler.textsources import BOOKS, USE_CASE, known_roots
from ostler.textstore import BEHAVIOURS, RECORD_ROOTS, TABLES, Notice, RefreshReport, table_of

if TYPE_CHECKING:
    from ostler.model import Graph

_RANK_SQL = """
SELECT rowid, root, type, node, path, anchor, heading,
       bm25({table}, 0, 0, 0, 0, 0, 3.0, 10.0, 5.0, 1.0, 0, 0, 10.0) AS rank
FROM {table} WHERE {table} MATCH ?{where}
ORDER BY rank
"""
_SHOW_SQL = """
SELECT title, snippet({table}, 8, '[', ']', '…', 24), context, body
FROM {table} WHERE {table} MATCH ? AND rowid = ?
"""

ALL_ROOTS = "all"
_SCAFFOLD_TYPE = "fixture"
_HITS_PER_PAGE = 2
_KEY = "root, type, node, path, anchor, heading"
_HEAD_CHARS = 160


@dataclass(frozen=True)
class Entry:
    """One row as a ranking that reads no words sees it: its place, its names and the head of its text."""

    rowid: int
    key: tuple[str, ...]
    title: str
    slug: str
    head: str

    @property
    def heading(self) -> str:
        return self.key[5]

    @property
    def usual(self) -> bool:
        """Whether a search with no root and no type reads this entry."""
        return self.key[0] not in RECORD_ROOTS and self.key[1] != _SCAFFOLD_TYPE


def say(line: str) -> None:
    print(f"ostler search: {line}", file=sys.stderr)


def wanted_roots(graph: Graph, root: str | None, etype: str | None = None) -> set[str]:
    """The roots a search reads: every root for `all` or for a type only a record may have, the named roots for a comma
    list, else every root but the plans and history."""
    known = known_roots(graph)
    if root == ALL_ROOTS or (root is None and etype is not None and etype not in BOOK_KINDS):
        return known
    if root is None:
        return known - set(RECORD_ROOTS)
    named = {part.strip() for part in root.split(",") if part.strip()}
    if unknown := sorted(named - known):
        raise ValueError(f"no root is named {', '.join(unknown)}; the roots are {', '.join(sorted(known))}, or {ALL_ROOTS}")
    return named


def _scope(etype: str | None, root: str | None, service: str | None) -> tuple[str, list[Any]]:
    """The rows a search reads, as the tail of a WHERE clause and its values."""
    where = ""
    params: list[Any] = []
    if etype is not None:
        where += " AND type = ?"
        params.append(etype)
    elif root != ALL_ROOTS:
        where += " AND type != ?"
        params.append(_SCAFFOLD_TYPE)
    if root is None and (etype is None or etype in BOOK_KINDS):
        where += f" AND root NOT IN ({', '.join('?' * len(RECORD_ROOTS))})"
        params.extend(RECORD_ROOTS)
    elif root is not None and root != ALL_ROOTS:
        named = sorted({part.strip() for part in root.split(",") if part.strip()})
        where += f" AND root IN ({', '.join('?' * len(named))})"
        params.extend(named)
    if service is not None:
        where += " AND (root != ? OR source = ?)"
        params.extend((BOOKS, f"{BOOK_SOURCE}{service}"))
    return where, params


def _tables(etype: str | None, root: str | None) -> tuple[str, ...]:
    """The tables that hold the rows a search reads, so a search of the pages never walks the history."""
    if root is None and (etype is None or etype in BOOK_KINDS):
        return (BEHAVIOURS,)
    if root is None or root == ALL_ROOTS:
        return TABLES
    return tuple(sorted({table_of(part.strip()) for part in root.split(",") if part.strip()}))


@dataclass(frozen=True)
class _Match:
    rowid: int
    key: tuple[Any, ...]
    score: float
    table: str
    expression: str


def capped[T](ranked: Iterable[tuple[tuple[Any, ...], T]], depth: int) -> list[T]:
    """The first `depth` of a ranked run of keyed things: each key once, and no page more than twice. A use case counts as a page."""
    out: list[T] = []
    seen: set[tuple[Any, ...]] = set()
    per_page: Counter[str] = Counter()
    for key, thing in ranked:
        if len(out) == depth:
            break
        page = f"{key[3]}#{key[4]}" if key[1] == USE_CASE else key[3]
        if key in seen or per_page[page] == _HITS_PER_PAGE:
            continue
        seen.add(key)
        per_page[page] += 1
        out.append(thing)
    return out


class TextIndex:
    def __init__(self, conn: sqlite3.Connection, directory: str, epoch: str = "", same: textquery.Same = ()) -> None:
        self._conn = conn
        self._dir = directory
        self._epoch = epoch
        self._same = same

    @classmethod
    def open(cls, store: index.IndexStore | None, graph: Graph) -> TextIndex:
        same = books.book_settings(graph.code or graph.root).same_words
        if store is None or not store.enabled:
            return cls(textstore.memory(), ":memory:", same=same)
        return cls(textstore.connect(textstore.path_of(store, graph)), str(store.directory), store.epoch, same)

    def close(self) -> None:
        self._conn.close()

    def refresh(self, graph: Graph, roots: set[str] | None = None, notice: Notice = say) -> RefreshReport:
        """Bring the roots a search reads up to date, or every root."""
        return textstore.refresh(self._conn, graph, roots or known_roots(graph), self._epoch, self._dir, notice)

    def filled(self, roots: set[str]) -> bool:
        return textstore.filled(self._conn, roots)

    def sources(self) -> set[str]:
        return {row[0] for row in self._conn.execute("SELECT path FROM files")}

    def types(self) -> list[str]:
        return sorted({row[0] for table in TABLES for row in self._conn.execute(f"SELECT DISTINCT type FROM {table} WHERE type != ''")})

    def plays(self, use_case: str) -> list[Play]:
        return [Play(*row) for row in self._conn.execute("SELECT use_case, scenario, steps FROM plays WHERE use_case = ?", (use_case,))]

    def _matches(self, expressions: list[str], tables: tuple[str, ...], where: str, params: list[Any]) -> Iterator[tuple[tuple[Any, ...], _Match]]:
        for expression in expressions:
            found = [self._ranked_in(table, expression, where, params) for table in tables]
            for match in heapq.merge(*found, key=lambda match: match.score):
                yield match.key, match

    def _ranked_in(self, table: str, expression: str, where: str, params: list[Any]) -> Iterator[_Match]:
        for row in self._conn.execute(_RANK_SQL.format(table=table, where=where), [expression, *params]):
            yield _Match(row[0], row[1:7], row[7], table, expression)

    def _shown(self, match: _Match, full: bool) -> dict:
        title, snippet, context, body = self._conn.execute(_SHOW_SQL.format(table=match.table), (match.expression, match.rowid)).fetchone()
        root, kind, node, path, anchor, heading = match.key
        return {
            "root": root, "type": kind, "node": node, "path": path, "anchor": anchor, "heading": heading,
            "title": title, "score": round(-match.score, 3), "snippet": snippet,
            **({"context": context} if context else {}),
            **({"body": body} if full else {}),
        }

    def ranked(
        self,
        q: str,
        *,
        depth: int,
        etype: str | None = None,
        root: str | None = None,
        raw: bool = False,
        service: str | None = None,
        full: bool = False,
    ) -> list[tuple[int, dict]]:
        """The word ranking to a depth: each hit with the row it came from."""
        expressions = [q] if raw else textquery.expressions(q, self._same)
        if not expressions[0].strip():
            return []
        try:
            found = capped(self._matches(expressions, _tables(etype, root), *_scope(etype, root, service)), depth)
            return [(match.rowid, self._shown(match, full)) for match in found]
        except sqlite3.OperationalError as exc:
            if not raw:
                raise
            raise ValueError(str(exc)) from exc

    def holds_every(self, q: str, *, etype: str | None = None, root: str | None = None, service: str | None = None) -> bool:
        """Whether one row holds every word a question is about."""
        where, params = _scope(etype, root, service)
        every = textquery.every(q, self._same)
        return any(self._conn.execute(f"SELECT 1 FROM {table} WHERE {table} MATCH ?{where} LIMIT 1", [every, *params]).fetchone()
                   for table in _tables(etype, root))

    def search(
        self,
        q: str,
        *,
        etype: str | None = None,
        root: str | None = None,
        limit: int = 10,
        raw: bool = False,
        service: str | None = None,
        full: bool = False,
    ) -> list[dict]:
        return [
            hit for _, hit in self.ranked(q, depth=limit, etype=etype, root=root, raw=raw, service=service, full=full)
        ]

    def entries(
        self, *, head: int, etype: str | None = None, root: str | None = None, service: str | None = None
    ) -> list[Entry]:
        """Every row a search with these filters reads, in the order they were indexed."""
        where, params = _scope(etype, root, service)
        return sorted((
            Entry(r[0], r[1:7], r[7], r[8], r[9]) for table in _tables(etype, root) for r in self._conn.execute(
                f"SELECT rowid, {_KEY}, title, slug, substr(body, 1, ?) FROM {table} WHERE 1{where}", [head, *params])
        ), key=lambda entry: entry.rowid)

    def hits(self, rowids: list[int], *, full: bool = False) -> dict[int, dict]:
        """A hit for each row no word matched: the head of its text stands where the matched words would."""
        found = (row for table in TABLES for row in self._conn.execute(
            f"SELECT rowid, {_KEY}, title, substr(body, 1, ?), length(body), context, body FROM {table} "
            f"WHERE rowid IN ({', '.join('?' * len(rowids))})", [_HEAD_CHARS, *rowids]))
        return {
            r[0]: {
                "root": r[1], "type": r[2], "node": r[3], "path": r[4], "anchor": r[5], "heading": r[6],
                "title": r[7], "score": 0.0, "snippet": r[8] + ("…" if r[9] > _HEAD_CHARS else ""),
                **({"context": r[10]} if r[10] else {}),
                **({"body": r[11]} if full else {}),
            }
            for r in found
        }

    @classmethod
    def of(cls, rows: list[Row]) -> TextIndex:
        """An index of rows held in memory."""
        conn = textstore.memory()
        textstore.insert(conn, rows)
        return cls(conn, ":memory:")


def search_rows(rows: list[Row], q: str, **kw: Any) -> list[dict]:
    """Search rows held in memory, such as the elements of one loaded book."""
    ti = TextIndex.of(rows)
    try:
        return ti.search(q, **kw)
    finally:
        ti.close()


def render(hits: list[dict]) -> list[str]:
    """Two lines per hit: score, root and type, where it is and its heading; then the matched text, the way to it when known, and whether the app keeps a use case."""
    lines: list[str] = []
    for hit in hits:
        where = f"{hit['node']}#{hit['anchor']}" if hit["anchor"] else hit["node"]
        heading = f" — {hit['heading']}" if hit["heading"] else ""
        lines.append(f"{hit['score']:.3f}  {hit['root']}/{hit['type']}  {where}{heading}")
        lines.append(f"        {hit['snippet']}")
        lines.extend(f"        {hit[key]}" for key in ("context", "status") if hit.get(key))
    return lines
