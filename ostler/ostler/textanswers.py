"""One question asked of the text index: the pages found, that nothing says it, or that the search could not run."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ostler import index, textstore
from ostler.textindex import TextIndex, say, wanted_roots
from ostler.textrows import BOOK_SOURCE
from ostler.textsources import BOOKS, DESIGN, USE_CASE
from ostler.textstore import RefreshReport

if TYPE_CHECKING:
    from ostler.model import Graph


NEAREST = "no page holds every word of the question, so these are only the nearest pages"


class SearchFailed(RuntimeError):
    """The search could not run, so its silence says nothing about the product."""


@dataclass
class Answer:
    hits: list[dict[str, Any]]
    roots: list[str]
    notices: list[str] = field(default_factory=list)
    sure: bool = True

    def nothing(self, q: str) -> str:
        return f"nothing found: no page of {', '.join(self.roots)} says {q!r}"


def build(graph: Graph) -> RefreshReport:
    with closing(TextIndex.open(index.active(), graph)) as ti:
        return ti.refresh(graph)


def search(graph: Graph, q: str, **kw: Any) -> list[dict]:
    """The hits alone, with what the search has to say of itself on the error stream."""
    answer = ask(graph, q, **kw)
    for line in answer.notices:
        say(line)
    return answer.hits


def ask(graph: Graph, q: str, **kw: Any) -> Answer:
    if not any(c.isalnum() for c in q):
        raise ValueError(f"{q!r} holds no word to search for")
    roots = wanted_roots(graph, kw.get("root"), kw.get("etype"))
    notices: list[str] = []
    try:
        hits = _on_sound_index(graph, lambda ti: _asked(ti, graph, q, roots, notices, kw))
    except sqlite3.Error as exc:
        raise SearchFailed(f"the index cannot be read: {exc}") from exc
    sure = NEAREST not in notices
    return Answer(hits, sorted(roots), notices, bool(hits) and sure)


def _on_sound_index(graph: Graph, act: Callable[[TextIndex], list[dict]]) -> list[dict]:
    """Run on the index of this checkout. The index is a cache, so one that is damaged is thrown away and read again."""
    store = index.active()
    try:
        with closing(TextIndex.open(store, graph)) as ti:
            return act(ti)
    except sqlite3.DatabaseError as exc:
        if store is None or not store.enabled or not _damaged(exc):
            raise
        textstore.discard(textstore.path_of(store, graph))
    with closing(TextIndex.open(store, graph)) as ti:
        return act(ti)


def _damaged(exc: sqlite3.DatabaseError) -> bool:
    return getattr(exc, "sqlite_errorcode", 0) & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def _asked(ti: TextIndex, graph: Graph, q: str, roots: set[str], notices: list[str], kw: dict[str, Any]) -> list[dict]:
    from ostler.hybrid import search as hybrid

    try:
        ti.refresh(graph, roots, notices.append)
    except sqlite3.OperationalError as exc:
        if not ti.filled(roots):
            raise SearchFailed(f"the index has never been filled and cannot be written: {exc}") from exc
        notices.append(f"the index could not be brought up to date ({exc}), so the last edits may be missing")
    if kw.get("service") and BOOKS in roots:
        kw = {**kw, "service": _service(ti, str(kw["service"]))}
    hits = hybrid.ask(ti, q, notice=notices.append, **kw)
    etype = kw.get("etype")
    if hits and not kw.get("raw") and not ti.holds_every(q, etype=etype, root=kw.get("root"), service=kw.get("service")):
        notices.append(NEAREST)
    if not hits and etype and etype not in (kinds := ti.types()):
        notices.append(f"no page is of kind {etype}; the kinds are {', '.join(kinds)}")
    if any(hit["type"] in (USE_CASE, DESIGN) for hit in hits):
        from ostler.textstatus import with_status

        return with_status(ti, graph, hits)
    return hits


def _service(ti: TextIndex, asked: str) -> str:
    """The module of a service book, from its whole name or its last part."""
    books = sorted(source.removeprefix(BOOK_SOURCE) for source in ti.sources() if source.startswith(BOOK_SOURCE))
    named = [module for module in books if module == asked or module.endswith(f".{asked}")]
    if len(named) != 1:
        raise ValueError(f"{'several service books are' if named else 'no service book is'} named {asked}; the books are {', '.join(books) or 'none'}")
    return named[0]
