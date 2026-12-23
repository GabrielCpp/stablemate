"""What a search cannot answer: the pages no root reads, and the questions whose answer comes too late."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ostler._vendor.stablemate_core import books, config as core_config
from ostler.textanswers import ask
from ostler.book import pages
from ostler.book.index import parse
from ostler.textrows import book_texts
from ostler.textsources import DOCS, book_root, documents, known_roots, markdown_under

if TYPE_CHECKING:
    from ostler.model import Graph
    from ostler.textstore import Notice

_LINE_RE = re.compile(r":\d+$")
_BOOK_PAGES = ("decision", "question", "page")


def unread(graph: Graph, notice: Notice) -> list[Path]:
    """Each markdown page in a folder that says how the product behaves, and that no search reads."""
    read = {doc.path.resolve() for doc in documents(graph, known_roots(graph), notice)}
    read |= {path.resolve() for path in _book_pages(graph, notice)}
    folders = {folder.resolve() for folder in _folders(graph, notice)}
    written = {path.resolve() for folder in folders for path in markdown_under(folder)}
    return sorted(written - read)


def _folders(graph: Graph, notice: Notice) -> Iterator[Path]:
    start = graph.code or graph.root
    root = book_root(graph, notice)
    if root is not None:
        yield Path(root) / books.package_folder(books.service_package(start))
        yield from (Path(level.folder) for level in pages.levels(root, str(start)))
    if (kept := books.manuals_home(start)) is not None:
        yield kept
    yield core_config.resolve_artifacts_dir() / DOCS
    yield books.book_settings(start).folder / DOCS


def _book_pages(graph: Graph, notice: Notice) -> Iterator[Path]:
    for module, text in book_texts(graph, notice):
        folder = Path(book_root(graph, notice) or "", *module.split("."))
        for entry in parse(text or ""):
            if entry.kind in _BOOK_PAGES:
                yield folder / _LINE_RE.sub("", entry.address)


@dataclass(frozen=True)
class Question:
    ask: str
    finds: tuple[str, ...]


@dataclass(frozen=True)
class Late:
    """A question whose answer is not in the first hits, with the hits that stood there."""

    question: Question
    instead: tuple[str, ...]

    def line(self) -> str:
        wanted = " or ".join(self.question.finds) or "nothing"
        return f"{self.question.ask!r} wants {wanted}, and gives {', '.join(self.instead) or 'nothing'}"


def read_questions(path: Path) -> list[Question]:
    found = tomllib.loads(path.read_text(encoding="utf-8")).get("question", [])
    if not found:
        raise ValueError(f"{path} holds no [[question]] table")
    return [Question(str(each["ask"]), tuple(each["finds"])) for each in found]


def late(graph: Graph, questions: list[Question], top: int, notice: Notice) -> list[Late]:
    """The questions the search answers late. A question no page answers is late when a page seems to hold every word of it."""
    found: list[Late] = []
    for question in questions:
        answer = ask(graph, question.ask, limit=top)
        for line in answer.notices:
            notice(line)
        shown = tuple(f"{hit['node']}#{hit['anchor']}" if hit["anchor"] else hit["node"] for hit in answer.hits)
        places = (*shown, *(hit["node"] for hit in answer.hits))
        right = any(place.endswith(wanted) for place in places for wanted in question.finds) if question.finds else not answer.sure
        if not right:
            found.append(Late(question, shown))
    return found
