"""What a search finds in a Format 1 book: every element with its whole text, every page in its folder, and what each scenario plays."""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ostler.book.search import Item
from ostler.servicebook import proving, words
from ostler.servicebook.loading import Book
from ostler.servicebook.scenarios import held, of_book
from ostler.textrows import PLAY
from ostler.textsources import markdown_under

_DECLARED = ((words.Actor, "actor"), (words.Dependency, "dependency"), (words.Flag, "flag"), (proving.Fixture, "fixture"))
_QUESTIONS = "QUESTIONS.md"


def element_kind(element: Any) -> str:
    if isinstance(element, type):
        if issubclass(element, words.Interaction):
            return "interaction"
        if issubclass(element, (words.Endpoint, words.Command, words.Heard, words.Tick)):
            return "endpoint"
        if issubclass(element, (words.Screen, words.Frame)):
            return "screen"
        if issubclass(element, words.Action):
            return "action"
        if issubclass(element, (words.Journey, words.Promise)):
            return "journey"
        if issubclass(element, words.Record):
            return "record"
        if issubclass(element, words.State):
            return "state"
        if issubclass(element, words.Resource):
            return "resource"
        if issubclass(element, words.Dependency):
            return "dependency"
    return next((name for of, name in _DECLARED if isinstance(element, of)), "element")


def index_items(book: Book) -> list[Item]:
    return [*_elements(book), *_pages(book), *_plays(book)]


def _elements(book: Book) -> Iterator[Item]:
    written: dict[Path, dict[str, str]] = {}
    for key, element in sorted(book.elements.items()):
        file = book.file(element)
        if file not in written:
            written[file] = _written(file) if file.is_file() else {}
        name = book.names[id(element)]
        doc = [line.strip() for line in (element.__doc__ or "").splitlines()] if isinstance(element, type) else []
        source = getattr(element, "source", "")
        lines = [*doc, f"source: {source}" if isinstance(source, str) and source else "", *written[file].get(name, "").splitlines()]
        yield Item(element_kind(element), f"{book.module}:{key}", name, tuple(line for line in lines if line.strip()) or (name,))


def _written(file: Path) -> dict[str, str]:
    """The text of each name a file of the book declares, without its docstring."""
    source = file.read_text(encoding="utf-8")
    lines = source.splitlines()
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            first = min([node.lineno, *(each.lineno for each in node.decorator_list)])
            kept = lines[first - 1 : node.end_lineno]
            if ast.get_docstring(node, clean=False) is not None:
                doc = node.body[0]
                kept = [*lines[first - 1 : doc.lineno - 1], *lines[doc.end_lineno or doc.lineno : node.end_lineno]]
            found[node.name] = "\n".join(kept)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    found[target.id] = "\n".join(lines[node.lineno - 1 : node.end_lineno])
    return found


def _pages(book: Book) -> Iterator[Item]:
    for path in markdown_under(book.folder):
        inside = path.relative_to(book.folder)
        kind = "decision" if "decisions" in inside.parts[:-1] else "question" if path.name == _QUESTIONS else "page"
        lines = tuple(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
        if lines:
            yield Item(kind, inside.as_posix(), path.stem, lines)


def _plays(book: Book) -> Iterator[Item]:
    return (Item(PLAY, scenario.manual, scenario.__name__, (json.dumps(held(scenario)),)) for scenario in of_book(book))
