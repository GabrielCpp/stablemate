"""`ostler index`: build the word index, embed its entries for search by meaning, and fetch the model that embeds."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from collections.abc import Callable
from typing import TYPE_CHECKING

from ostler import index, textindex
from ostler.hybrid import search as hybrid, supply
from ostler.hybrid.ranking import PASSAGE_BODY
from ostler.hybrid.store import VectorStore, store_path
from ostler.hybrid.topup import BATCH, top_up

if TYPE_CHECKING:
    from ostler.model import Graph

_PROGRESS_EVERY = 10 * BATCH


def _build(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    report = textindex.build(graph)
    if args.json:
        out(json.dumps(report.as_dict(), indent=2))
    else:
        out(
            f"indexed {report.sections} sections from {report.files} files "
            f"({report.indexed} refreshed, {report.removed} removed) in {report.dir}"
        )
    return 0


def _progress(done: int, total: int) -> None:
    if done == total or done % _PROGRESS_EVERY == 0:
        print(f"embedded {done} of {total}", file=sys.stderr)


def _embed(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    encoder = hybrid.encoder()
    if encoder is None:
        print(f"error: {supply.lacking()}", file=sys.stderr)
        return 2
    ti = textindex.TextIndex.open(index.active(), graph)
    try:
        ti.refresh(graph)
        entries = ti.entries(head=PASSAGE_BODY)
    finally:
        ti.close()
    store = VectorStore.open()
    try:
        report = top_up(entries, encoder, store, _progress)
    finally:
        store.close()
    if args.json:
        out(json.dumps({**report.as_dict(), "encoder": encoder.identity, "store": str(store_path())}, indent=2))
    else:
        out(f"embedded {report.embedded} of {report.passages} passages from {report.entries} entries "
            f"with {encoder.identity} in {store_path()}")
    return 0


def _fetch(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    return supply.fetch(args.yes, out)


def run(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    return {"build": _build, "embed": _embed, "fetch-model": _fetch}[args.op](graph, args, out)
