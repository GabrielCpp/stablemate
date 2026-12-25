"""What a layered book says of its items: one item in full, the search index, and the decisions."""
from __future__ import annotations

import argparse
import difflib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ostler import words
from ostler.book import decisions, index
from ostler.book.search import Item
from ostler.layered import chains, folder, replaying, sources, trips, walking
from ostler.layered.effects_listing import screen_listing
from ostler.layered.shelf import folder_of, refused
from ostler.servicebook.verbs import load_decisions
from ostler.textsources import markdown_under

KINDS: tuple[tuple[type, str], ...] = (
    (words.Around, "action"),
    (words.Core, "action"),
    (words.Move, "action"),
    (words.Record, "record"),
    (words.Place, "resource"),
)


def kind_of(value: Any) -> str:
    if isinstance(value, type) and issubclass(value, words.Entry):
        return "screen" if issubclass(value, words.Screen) else "endpoint"
    if isinstance(value, words.World):
        return "journey"
    if folder.home(value) == "rules":
        return "rule"
    return next((name for base, name in KINDS if isinstance(value, type) and issubclass(value, base)), "element")


def written(book: Path) -> dict[str, str]:
    """The Python of each item, as its file holds it."""
    said: dict[str, str] = {}
    for file in folder.files(book):
        text = file.read_text(encoding="utf-8")
        rows = text.splitlines()
        for name, node in folder.own(text):
            first = min(part.lineno for part in (node, *getattr(node, "decorator_list", ())))
            said[name] = "\n".join(rows[first - 1:node.end_lineno])
    return said


def items(book: Path, module: str) -> Iterator[Item]:
    ns = folder.load(book)
    said = written(book)
    for name, at in ns["__files__"].items():
        if at != "service.py":
            lines = tuple(line for line in said[name].splitlines() if line.strip())
            yield Item(kind_of(ns[name]), f"{module}:{at.removesuffix('.py').replace('/', '.')}.{name}", name, lines)
    for page in markdown_under(book):
        inside = page.relative_to(book)
        lines = tuple(line.strip() for line in page.read_text(encoding="utf-8").splitlines() if line.strip())
        if lines:
            yield Item("decision" if "decisions" in inside.parts else "page", inside.as_posix(), page.stem, lines)


def index_text(book: Path, module: str) -> str:
    return index.render(list(items(book, module)))


def indexed(root: Path, args: argparse.Namespace) -> int:
    book = folder_of(root, args.service)
    path = index.cache_path(str(book))
    print(f"{path}: {'changed' if index.store(path, index_text(book, args.service)) else 'unchanged'}")
    return 0


def worked_out(ns: dict[str, Any], item: Any) -> Iterator[str]:
    """What follows from the book and that no file writes down: what a page's controls lead to, what is met after a save, and which entries hand each other a value."""
    if isinstance(item, type) and issubclass(item, words.Screen):
        yield from ("\nleads to", *screen_listing(ns, walking.sub(ns, words.Screen), item)[0][1:])
    for trip in trips.trips(ns):
        if trip.page is item:
            yield f"\nread back: {trip}"
            yield from (f"  {question.replace('_', ' ')}: {answer}" for question, answer in trips.answers(trip, ns).items())
    met = [f"  {first}  ->  {second}{label}\n      {ends}" for first, second, label, ends in chains.chains(ns) if item in (first.entry, second.entry)]
    yield from ("\nchains", *met) if met else ()


def explain(root: Path, args: argparse.Namespace) -> int:
    book = folder_of(root, args.service)
    graph = replaying.graph(book)
    came, name = graph.ns["__files__"], args.name
    if name not in came:
        near = difflib.get_close_matches(name, came, n=3)
        return refused(f"{args.service} has no {name}" + (f". It has {', '.join(near)}" if near else ""))
    print(f"{name}  {kind_of(graph.ns[name])}  {came[name]}\n")
    print(written(book)[name])
    told = {
        "used by": [each for each in graph.users(name) if each in came],
        "uses": sorted(graph.use.get(name, set()) & set(came) - {name}),
        "code": [line.pointer for line in sources.read(book).lines if line.at == came[name]],
        "decided": [each.line() for each in decisions.select(load_decisions(book), None, name)],
    }
    print("".join(f"\n{label}: {', '.join(found)}" for label, found in told.items() if found))
    print("\n".join(worked_out(graph.ns, graph.ns[name])))
    return 0


def decided(root: Path, args: argparse.Namespace) -> int:
    book = folder_of(root, args.service)
    held = load_decisions(book)
    if args.unexplained:
        named = {name for each in held for name in each.elements}
        ns = folder.load(book)
        print("\n".join(sorted(name for name in ns["__files__"] if name not in named and args.kind in (None, kind_of(ns[name])))))
        return 0
    for each in decisions.select(held, args.story, args.element):
        print(each.line())
    return 0
