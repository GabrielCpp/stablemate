"""Unified CLI verb implementations for Format 1 books: cells, index, decisions, and play report output."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from ostler.book import cellselect, decisions as book_decisions, index as book_index
from ostler.servicebook import words
from ostler.servicebook.cases import Reader, reader_of
from ostler.servicebook.indexing import element_kind, index_items
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.report import Report
from ostler.servicebook.routes import Routes
from ostler.servicebook.scope import reach
from ostler.servicebook.stamping import STAMPS, unread
from ostler.servicebook.trust import TrustCounts, collapse_notes, collapse_value_buckets, row_bucket

_CELL_ENTRY = re.compile(r"^- (?P<name>[A-Za-z_]\w*)\b")


def write_play_report(report: Report, book: Book, out_dir: str | Path) -> Path:
    """Write a markdown play report compatible with QA base-play and review parsers."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{book.service.name}.md"
    lines = [f"# {book.module}", "", report.text()]
    if report.passed:
        lines += ["", "## Passed", "", *(f"- {name}" for name in report.passed)]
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
    reader = reader_of(library)
    found = reach(reader, [book], [], since=since, story=story, app=app, once=True)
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


def build_index(book: Book) -> str:
    return book_index.render(index_items(book))


def index_command(book: Book) -> int:
    path = book_index.cache_path(str(book.folder))
    changed = book_index.store(path, build_index(book))
    print(f"{path}: {'changed' if changed else 'unchanged'}")
    return 0


def load_decisions(folder: Path) -> list[book_decisions.Decision]:
    found: list[book_decisions.Decision] = []
    seen: set[Path] = set()
    for base in (folder, *sorted(p.parent for p in folder.rglob("decisions") if p.is_dir())):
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
    loaded = load_decisions(book.folder)
    if unexplained:
        named = {item for decision in loaded for item in decision.elements}
        missing = [
            name
            for name, elem in sorted(book.elements.items())
            if isinstance(elem, type)
            and (kind is None or element_kind(elem) == kind)
            and name not in named
        ]
        print("\n".join(missing))
        return 0
    for decision in book_decisions.select(loaded, story, element):
        print(decision.line())
    return 0


def _stamps_status(book: Book, library: Library, apps: Mapping[str, str]) -> str:
    if book.vendor:
        return "vendor"
    if not (book.folder / STAMPS).is_file():
        return "missing"
    app = apps.get(book.repository)
    if not app:
        return f"unchecked (repo {book.repository} not provided)"
    told = unread(book, app, library=library, apps=apps)
    if told.unchecked:
        return f"unchecked ({', '.join(told.unchecked)})"
    return "stale" if (told.elements or told.files) else "current"


def trust_counts(reader: Reader, routes: Routes, book: Book, apps: Mapping[str, str]) -> TrustCounts:
    playable = unseen_p = unseen_u = outage = 0
    collapsed: list[str] = []
    for surface in reader.interfaces(book):
        found = reader.cases(surface)
        untested = routes.untested(surface)
        vbuckets = collapse_value_buckets(reader, surface, routes)
        collapsed.extend(collapse_notes(reader, surface))
        for row in found.rows:
            kind, _ = row_bucket(surface, found.varied, row.values, untested, book.unseen, vbuckets)
            if kind == "playable":
                playable += 1
            elif kind == "unseen_proven":
                unseen_p += 1
            elif kind == "unseen_unproven":
                unseen_u += 1
            else:
                outage += 1
    return TrustCounts(
        book.service.name, book.module, _stamps_status(book, reader.library, apps),
        playable, unseen_p, unseen_u, outage, collapsed, book.service.format,
    )
