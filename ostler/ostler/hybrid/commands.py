"""`ostler index`: build the word index, check what it covers and how well it answers, embed its entries for search by meaning, and fetch the model that embeds."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler import index, textanswers, textcoverage, textindex, textsources
from ostler.hybrid import search as hybrid, supply
from ostler.hybrid.ranking import PASSAGE_BODY
from ostler.hybrid.store import VectorStore, store_path
from ostler.hybrid.topup import BATCH, top_up
from ostler.textstore import HISTORY

if TYPE_CHECKING:
    from ostler.model import Graph

_PROGRESS_EVERY = 10 * BATCH


def add_parser(sub: Any) -> None:
    ix = sub.add_parser("index", help="the full-text index over every document root")
    ixs = ix.add_subparsers(dest="op", required=True)
    ixb = ixs.add_parser("build", help="build or refresh the index and report its counts")
    ixb.add_argument("--json", action="store_true")
    ixc = ixs.add_parser("check", help="list each page that says how the product behaves and that no search reads")
    ixc.add_argument("--json", action="store_true")
    ixq = ixs.add_parser("ask", help="ask each question of a file, and list those whose answer is not in the first hits")
    ixq.add_argument("questions", help="a file of `[[question]]` tables, each with `ask` and `finds`")
    ixq.add_argument("--top", type=int, default=3, help="how many hits may stand before the answer is late")
    ixe = ixs.add_parser("embed", help="embed each entry the vector store lacks, so search also ranks by meaning")
    ixe.add_argument("--json", action="store_true")
    ixf = ixs.add_parser("fetch-model", help="say which model search by meaning runs on, and download it on --yes")
    ixf.add_argument("--yes", action="store_true", help="download the model; without it nothing is downloaded")


def _build(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    report = textanswers.build(graph)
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
        roots = textsources.known_roots(graph) - set(HISTORY)
        ti.refresh(graph, roots)
        entries = ti.entries(head=PASSAGE_BODY, root=",".join(sorted(roots)))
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


def _check(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    missed = [str(path) for path in textcoverage.unread(graph, textindex.say)]
    if args.json:
        out(json.dumps(missed, indent=2))
    else:
        for path in missed:
            out(path)
        out(f"{len(missed)} pages are read by no search" if missed else "every page is read by a search")
    return 1 if missed else 0


def _ask(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    questions = textcoverage.read_questions(Path(args.questions))
    missed = textcoverage.late(graph, questions, args.top, textindex.say)
    for each in missed:
        out(each.line())
    out(f"{len(questions) - len(missed)} of {len(questions)} questions are answered in the first {args.top} hits")
    return 1 if missed else 0


def run(graph: Graph, args: Namespace, out: Callable[[str], None]) -> int:
    return {"build": _build, "check": _check, "ask": _ask, "embed": _embed, "fetch-model": _fetch}[args.op](graph, args, out)
