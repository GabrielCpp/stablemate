"""One search over a text index: the word ranking alone, or fused with the ranking by meaning when this machine has
an encoder and vectors made with it."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ostler.hybrid.encoder import Encoder
from ostler.hybrid.fusion import fuse
from ostler.hybrid.ranking import DEPTH, PASSAGE_BODY, nearest, passage, question
from ostler.hybrid.store import VectorStore, fingerprint
from ostler.textindex import Entry, TextIndex, capped, say

EMBED_COMMAND = "ostler index embed"
CAUGHT_UP = 2


@dataclass(frozen=True)
class Meaning:
    encoder: Encoder
    store: VectorStore


def encoder() -> Encoder | None:
    """The encoder this machine can run, or None when it lacks the runtime or the model."""
    from ostler.hybrid import supply
    from ostler.hybrid.local import LocalTransformer

    return None if supply.lacking() else LocalTransformer(supply.model_dir())


def meaning() -> Meaning | None:
    """What this machine ranks by meaning with, or None when it has no encoder or no vectors made with it."""
    store = VectorStore.existing()
    if store is None:
        return None
    found = encoder()
    if found is None or not store.holds(found.identity):
        store.close()
        return None
    return Meaning(found, store)


def search(
    ti: TextIndex,
    q: str,
    by_meaning: Meaning | None,
    *,
    etype: str | None = None,
    root: str | None = None,
    limit: int = 10,
    raw: bool = False,
    service: str | None = None,
    full: bool = False,
    notice: Callable[[str], None] = say,
) -> list[dict]:
    """The hits of a search. A raw query is word syntax, so it is ranked by words alone. An entry with no vector stands
    in the ranking by meaning where the word ranking put it, so a fresh edit is not ranked below its older neighbours.
    A search embeds a few of what is missing, so small edits never wait for a pass and no search waits long. A corpus
    no pass has read is ranked by words."""
    if by_meaning is None or raw or not any(c.isalnum() for c in q):
        return ti.search(q, etype=etype, root=root, limit=limit, raw=raw, service=service, full=full)
    entries = ti.entries(head=PASSAGE_BODY, etype=etype, root=root, service=service)
    marks = [fingerprint(passage(entry)) for entry in entries]
    held = by_meaning.store.vectors(by_meaning.encoder.identity, marks)
    if held:
        held |= _caught_up(by_meaning, [entry for entry, mark in zip(entries, marks, strict=True) if entry.usual and mark not in held], notice)
    known = [(entry, held[mark]) for entry, mark in zip(entries, marks, strict=True) if mark in held]
    missing = sum(1 for entry, mark in zip(entries, marks, strict=True) if entry.usual and mark not in held)
    if missing:
        notice(f"{missing} of {len(entries)} entries have no vector and are ranked by words alone: "
               f"run `{EMBED_COMMAND}`")
    depth = max(DEPTH, limit)
    words = ti.ranked(q, depth=depth, etype=etype, root=root, service=service, full=full)
    if not known:
        return [hit for _, hit in words[:limit]]
    order = nearest(by_meaning.encoder.query(question(q)), [vector for _, vector in known])
    near = capped(((known[at][0].key, known[at][0].rowid) for at in order), depth)
    embedded = {entry.rowid for entry, _ in known}
    for rank, (rowid, _) in enumerate(words):
        if rowid not in embedded:
            near.insert(rank, rowid)
    key_of = {entry.rowid: entry.key for entry in entries}
    fused = fuse([[rowid for rowid, _ in words], near])
    top = capped(((key_of[rowid], (rowid, score)) for rowid, score in fused), limit)
    by_words = dict(words)
    by_head = ti.hits([rowid for rowid, _ in top if rowid not in by_words], full=full)
    return [{**(by_words.get(rowid) or by_head[rowid]), "score": round(score, 3)} for rowid, score in top]


def _caught_up(by_meaning: Meaning, entries: list[Entry], notice: Callable[[str], None]) -> dict[str, bytes]:
    texts = sorted(set(map(passage, entries)), key=len)[:CAUGHT_UP]
    if not texts:
        return {}
    made = dict(zip(map(fingerprint, texts), by_meaning.encoder.passages(texts), strict=True))
    try:
        by_meaning.store.keep(by_meaning.encoder.identity, made.items())
    except sqlite3.OperationalError as exc:
        notice(f"the vectors of {len(made)} entries could not be kept: {exc}")
    return made


def ask(ti: TextIndex, q: str, *, notice: Callable[[str], None] = say, **kw: Any) -> list[dict]:
    """A search ranked with whatever this machine has."""
    try:
        by_meaning = meaning()
    except sqlite3.Error as exc:
        notice(f"the vectors cannot be read ({exc}), so pages are ranked by words alone")
        by_meaning = None
    try:
        return search(ti, q, by_meaning, notice=notice, **kw)
    finally:
        if by_meaning is not None:
            by_meaning.store.close()
