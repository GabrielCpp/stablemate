"""Unified CLI verb implementations for Format 1 books: cells, index, decisions, and play report output."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ostler.book import cellselect, decisions as book_decisions, index as book_index
from ostler.book.search import Item
from ostler.servicebook import words
from ostler.servicebook.cases import Reader
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.report import Report
from ostler.servicebook.routes import Routes
from ostler.servicebook.scope import reach
from ostler.servicebook.trust import collapse_value_buckets, row_bucket

_CELL_ENTRY = re.compile(r"^- (?P<name>[A-Za-z_]\w*)\b")


def _element_kind(element: Any) -> str:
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
    return "element"


def write_play_report(report: Report, book: Book, out_dir: str | Path) -> Path:
    """Write a markdown play report compatible with QA base-play and review parsers."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{book.service.name}.md"
    lines = [f"# {book.module}", "", report.text()]
    journey_findings = [
        f for f in report.findings
        if f.kind == "journeys"
        or (
            isinstance(book.elements.get(f.element), type)
            and issubclass(book.elements[f.element], (words.Journey, words.Promise))
        )
    ]
    call_findings = [f for f in report.findings if f not in journey_findings]
    for finding in journey_findings:
        lines += ["", f"## FAIL {finding.element}", "", finding.text()]
    if call_findings:
        lines += ["", "## Failures"]
        for finding in call_findings:
            lines += ["", finding.text()]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def cells_from_file(path: str | Path) -> tuple[str, ...]:
    """Extract surface element names listed under `## Cells to play` in *path*."""
    file = Path(path)
    if not file.is_file():
        return ()
    inside = False
    names: list[str] = []
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = line.strip() == cellselect.PLAYED
        elif inside and (matched := _CELL_ENTRY.match(line.strip())):
            name = matched.group("name")
            if name not in names:
                names.append(name)
    return tuple(names)


def cells_command(
    library: Library,
    book: Book,
    *,
    app: str | None,
    since: str | None,
    story: str | None,
) -> int:
    """List playable and unreached cases touched by a change in `ostler book cells` markdown format."""
    reader = Reader(library)
    found = reach(reader, [book], [], since=since, story=story, app=app)
    routes = Routes(reader, library.siblings(book.repository))
    played: list[str] = []
    unreached: list[str] = []
    for surface, shown in found.surfaces:
        cases = reader.cases(surface, shown)
        untested = routes.untested(surface)
        vbuckets = collapse_value_buckets(reader, surface, routes)
        for row in cases.rows:
            bkind, _ = row_bucket(surface, cases.varied, row.values, untested, book.unseen, vbuckets)
            label = f"{surface.__name__}: {row.outcome} ({surface.__name__})"
            if bkind == "playable":
                if label not in played:
                    played.append(label)
            elif bkind == "unseen_unproven":
                if label not in unreached:
                    unreached.append(label)
    print(cellselect.PLAYED)
    for item in played:
        print(f"- {item}")
    print()
    print(cellselect.UNREACHED)
    for item in unreached:
        print(f"- {item}")
    return 0


def index_items(book: Book) -> list[Item]:
    items: list[Item] = []
    for name, element in sorted(book.elements.items()):
        if not isinstance(element, type):
            continue
        kind = _element_kind(element)
        doc = (element.__doc__ or "").strip().splitlines()
        summary = doc[0].strip() if doc else name
        source = getattr(element, "source", "")
        src_line = f"source: {source}" if isinstance(source, str) and source else ""
        lines = tuple(line for line in (summary, src_line) if line)
        items.append(Item(kind=kind, address=f"{book.module}:{name}", name=name, lines=lines))
    return items


def build_index(book: Book) -> str:
    return book_index.render(index_items(book))


def index_command(book: Book) -> int:
    path = book_index.cache_path(str(book.folder))
    changed = book_index.store(path, build_index(book))
    print(f"{path}: {'changed' if changed else 'unchanged'}")
    return 0


def _load_book_decisions(book: Book) -> list[book_decisions.Decision]:
    found: list[book_decisions.Decision] = []
    seen: set[Path] = set()
    for base in (book.folder, *sorted(p.parent for p in book.folder.rglob("decisions") if p.is_dir())):
        dec_dir = base / "decisions"
        if dec_dir.is_dir() and dec_dir not in seen:
            seen.add(dec_dir)
            for md in sorted(dec_dir.glob("*.md")):
                found.append(book_decisions.parse(str(md)))
    return found


def decisions_command(
    book: Book,
    *,
    story: str | None,
    element: str | None,
    unexplained: bool,
    kind: str | None,
) -> int:
    loaded = _load_book_decisions(book)
    if unexplained:
        named = {item for decision in loaded for item in decision.elements}
        missing = [
            name
            for name, elem in sorted(book.elements.items())
            if isinstance(elem, type)
            and (kind is None or _element_kind(elem) == kind)
            and name not in named
        ]
        print("\n".join(missing))
        return 0
    for decision in book_decisions.select(loaded, story, element):
        print(decision.line())
    return 0
