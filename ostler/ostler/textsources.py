"""The markdown files the text index reads, each in one root: the records, the pages, the manuals, the system design and the docs."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ostler._vendor.stablemate_core import books, config as core_config
from ostler.registry import REGISTRY_BY_NAME, SPEC_DIR

if TYPE_CHECKING:
    from ostler.model import Graph

BOOKS = "books"
PAGES = "pages"
MANUALS = "manuals"
SYSTEMS = "systems"
DOCS = "docs"
SPECS = "specs"
MILESTONES = "milestones"
USE_CASE = "use-case"
DESIGN = "design"
SKIPPED_FOLDERS = ("node_modules", "__pycache__")


@dataclass(frozen=True)
class Document:
    root: str
    path: Path
    type: str = ""
    superseded: bool = False
    name: str = ""


def markdown_under(base: Path, skip: Callable[[Path], bool] = lambda folder: False) -> list[Path]:
    """Every markdown file below `base`, without entering a hidden folder or one `skip` names."""
    found: list[Path] = []
    for here, folders, files in os.walk(base):
        folders[:] = sorted(
            name for name in folders
            if not name.startswith(".") and name not in SKIPPED_FOLDERS and not skip(Path(here, name))
        )
        found += [Path(here, name) for name in sorted(files) if name.endswith(".md")]
    return found


def known_roots(graph: Graph) -> set[str]:
    return {*graph.doc_roots, SPECS, PAGES, MANUALS, SYSTEMS, DOCS, BOOKS}


def _records(graph: Graph, reading: set[str]) -> Iterator[Document]:
    """The document roots. The epics root holds each story's spec documents, read as the specs root, and their run products, read by no root."""
    spec = REGISTRY_BY_NAME["spec"]
    for key, base in _bases(graph):
        if not base.is_dir():
            continue
        if key != spec.doc_root:
            if key in reading:
                yield from (Document(key, path) for path in markdown_under(base))
            continue
        if key in reading:
            yield from (Document(key, path) for path in markdown_under(base, _is_spec_folder(base)))
        if SPECS in reading:
            yield from (Document(SPECS, path) for path in sorted(base.glob(spec.location)))


def _is_spec_folder(base: Path) -> Callable[[Path], bool]:
    return lambda folder: folder.name == SPEC_DIR and len(folder.relative_to(base).parts) == 4


def _bases(graph: Graph) -> Iterator[tuple[str, Path]]:
    """Each document root, then the milestones of every product in the artifacts folder, so a search sees every product."""
    for key, base in graph.doc_roots.items():
        yield key, base
        products = core_config.resolve_artifacts_dir() / "products"
        if key == MILESTONES and products.is_dir():
            for home in sorted(products.iterdir()):
                yield key, home / MILESTONES


def _pages(graph: Graph, start: Path, notice: Callable[[str], None]) -> Iterator[Document]:
    """Every page of the company, team and product books the code reads: those `ostler book pages` lists, then the
    decisions and any other page kept beside them. Milestones and manuals are roots of their own."""
    from ostler.book import pages

    root = book_root(graph, notice)
    if root is None:
        return
    for level in pages.levels(root, str(start)):
        base = Path(level.folder)
        listed = {base / f"{page.slug}.md": page for page in pages.load(level)}
        own = (base / MILESTONES, base / MANUALS)
        for path in markdown_under(base, lambda folder, own=own: folder in own):
            page = listed.get(path)
            rel = path.relative_to(base)
            kind = "decision" if "decisions" in rel.parts[:-1] else level.kind
            yield Document(PAGES, path, kind, page is not None and page.superseded(), f"{level.address}/{rel.as_posix()}")


def book_root(graph: Graph, notice: Callable[[str], None]) -> str | None:
    from ostler.book.index import book_root as root_of

    try:
        return root_of(str(graph.root))
    except core_config.ConfigError as exc:
        notice(f"no book was read: {exc}")
        return None


def systems_folders(start: Path) -> list[Path]:
    """The system design folders beside the service books the code reads."""
    base = books.book_home(start) / books.package_folder(books.service_package(start))
    return [folder for folder in (base / SYSTEMS, *sorted(base.glob(f"*/{SYSTEMS}"))) if folder.is_dir()]


def _designs(start: Path) -> Iterator[Document]:
    """The system design pages and the manuals: a page under a `manuals` folder is a manual."""
    home = books.book_home(start)
    for folder in systems_folders(start):
        for path in markdown_under(folder):
            manual = MANUALS in path.relative_to(folder).parts[:-1] and path.name != "index.md"
            yield Document(MANUALS if manual else SYSTEMS, path, "manual" if manual else DESIGN, name=path.relative_to(home).as_posix())
    kept = books.manuals_home(start)
    if kept is not None:
        artifacts = core_config.resolve_artifacts_dir()
        for path in markdown_under(kept):
            yield Document(MANUALS, path, "manual", name=path.relative_to(artifacts).as_posix())


def _docs(graph: Graph, start: Path) -> Iterator[Document]:
    """The artifacts docs, then the docs of the code and the pages its manifest names, but for a page another root holds."""
    shared = core_config.resolve_artifacts_dir() / DOCS
    for path in markdown_under(shared):
        yield Document(DOCS, path, name=f"{DOCS}/{path.relative_to(shared).as_posix()}")
    settings = books.book_settings(start)
    taken = [base.resolve() for base in graph.doc_roots.values()]
    named = (path for pattern in settings.pages for path in sorted(settings.folder.glob(pattern)))
    for path in (*markdown_under(settings.folder / DOCS), *named):
        real = path.resolve()
        if not any(real.is_relative_to(base) for base in taken):
            yield Document(DOCS, path)


def documents(graph: Graph, reading: set[str], notice: Callable[[str], None]) -> list[Document]:
    """Every markdown document of the roots named here, each file once."""
    start = graph.code or graph.root
    candidates: list[Iterable[Document]] = [_records(graph, reading)]
    if PAGES in reading:
        candidates.append(_pages(graph, start, notice))
    if reading & {MANUALS, SYSTEMS}:
        candidates.append(doc for doc in _designs(start) if doc.root in reading)
    if DOCS in reading:
        candidates.append(_docs(graph, start))
    seen: set[str] = set()
    found: list[Document] = []
    for run in candidates:
        for doc in run:
            real = os.path.realpath(doc.path)
            if real not in seen and os.path.isfile(real):
                seen.add(real)
                found.append(doc)
    return found


def locate(graph: Graph, path: Path) -> tuple[str, str]:
    root = graph.root.resolve()
    real = path.resolve()
    rel = real.relative_to(root).as_posix() if real.is_relative_to(root) else real.as_posix()
    return rel.removesuffix(".md"), rel
