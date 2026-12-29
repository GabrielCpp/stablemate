"""The rows the text index holds: one per markdown section of every page `textsources` lists, one per use case of a
manual, and one per element, decision and question of every service book."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler import markdown
from ostler.textsources import BOOKS, DESIGN, MANUALS, USE_CASE, Document, book_root, locate

if TYPE_CHECKING:
    from ostler.model import Graph

_SPACE_RE = re.compile(r"\s+")
_H1_RE = re.compile(r"^# +(.+?)\s*$", re.MULTILINE)
_LINE_RE = re.compile(r":\d+$")

BOOK_SOURCE = "book:"
PLAY = "play"
BOOK_KINDS = ("rule", "defect", "endpoint", "interaction", "action", "journey", "screen", "component", "scene",
              "decision", "company", "team", "product", "question", "event", "outside", "router", "runtime", "resource",
              "record", "state", "dependency", "actor", "flag", "fixture", "element", "page", USE_CASE, "manual", DESIGN)


@dataclass(frozen=True)
class Row:
    root: str
    type: str
    node: str
    path: str
    anchor: str
    heading: str
    title: str
    slug: str
    body: str
    source: str = ""
    context: str = ""


@dataclass(frozen=True)
class Play:
    """What one scenario says of the use case it plays: each step it quotes, with what holds the step back."""

    use_case: str
    scenario: str
    steps: str


def book_rows(module: str, entries: Iterable[Any]) -> list[Row]:
    """One row per element of a service book: a decision's lines, and the rules of one action, share one row."""
    grouped: dict[tuple[str, str], tuple[str, str, list[str]]] = {}
    for entry in entries:
        if entry.kind == PLAY:
            continue
        address = _LINE_RE.sub("", entry.address) if entry.kind == "decision" else entry.address
        path = address if address.startswith(module) else f"{module}/{address}"
        _, _, lines = grouped.setdefault((entry.kind, path), (entry.name, entry.reach, []))
        lines.extend(entry.lines)
    return [
        Row(root=BOOKS, type=kind, node=path, path=path, anchor="", heading="", title=name, slug=name,
            body=_SPACE_RE.sub(" ", " ".join(lines)).strip(), source=f"{BOOK_SOURCE}{module}", context=reach)
        for (kind, path), (name, reach, lines) in grouped.items()
    ]


def book_plays(module: str, entries: Iterable[Any]) -> list[Play]:
    """The scenarios of a service book, each under the address its use case has in a search."""
    parts = module.split(".")
    folder = "/".join(parts[:2] if len(parts) > 2 else parts[:1])
    return [
        Play(
            entry.address if entry.address.startswith(("products/", "services/")) else f"{folder}/{entry.address}",
            f"{module}:{entry.name}",
            entry.lines[0],
        )
        for entry in entries
        if entry.kind == PLAY
    ]


def _text(section: markdown.Section) -> str:
    start = section.line_start + (1 if section.level else 0)
    end = section.children[0].line_start if section.children else section.line_end
    return _SPACE_RE.sub(" ", " ".join(section.body_lines[start:end])).strip()


def _use_cases(section: markdown.Section, trail: tuple[str, ...], node: str, rel: str) -> tuple[str, list[Row]]:
    """What a manual's section says before its use cases, and one row for each use case it holds."""
    from ostler.servicebook.scenarios import case_named

    start = section.line_start + (1 if section.level else 0)
    end = section.children[0].line_start if section.children else section.line_end
    lines = section.body_lines[start:end]
    heads = [(at, named) for at, line in enumerate(lines) if (named := case_named(line))]
    titled = case_named(f"## {section.title.strip()}") if section.level else None
    above = " > ".join(trail[:-1] if titled else trail)
    spans = [(0, titled)] if titled else []
    spans += heads
    ends = [*(at for at, _ in spans[1:]), len(lines)] if spans else []
    rows = [
        Row(root=MANUALS, type=USE_CASE, node=node, path=rel, anchor=code, heading=above, title=f"{code}. {wants}", slug=code,
            body=_SPACE_RE.sub(" ", " ".join(lines[at:stop])).strip() or wants, source=rel)
        for (at, (code, wants)), stop in zip(spans, ends, strict=True)
    ]
    before = lines[:spans[0][0]] if spans else lines
    return _SPACE_RE.sub(" ", " ".join(before)).strip(), rows


def _walk(
    sections: list[markdown.Section], trail: tuple[str, ...]
) -> list[tuple[markdown.Section, tuple[str, ...]]]:
    out: list[tuple[markdown.Section, tuple[str, ...]]] = []
    for section in sections:
        here = trail + ((section.title.strip(),) if section.level else ())
        out.append((section, here))
        out.extend(_walk(section.children, here))
    return out


def rows_for(
    root_key: str, path: Path, graph: Graph, etype: str = "", superseded: bool = False, name: str = ""
) -> list[Row]:
    from ostler import model

    doc = model.read_doc(path)
    fm = doc.frontmatter or {}
    node, rel = (name.removesuffix(".md"), name) if name else locate(graph, path)
    h1 = _H1_RE.search(doc.body)
    title = str(fm.get("title") or (h1.group(1) if h1 else ""))
    slug = str(fm.get("slug") or fm.get("id") or path.stem)
    etype = etype or str(fm.get("type") or "")
    anchors = model.document_anchors(doc)
    rows: list[Row] = []
    for section, trail in _walk(doc.sections, ()):
        heading = " > ".join(trail)
        if root_key == MANUALS:
            body, cases = _use_cases(section, trail, node, rel)
            rows.extend(cases)
        else:
            body = _text(section)
        if not body:
            continue
        if superseded:
            heading = f"{heading or title or path.stem} (superseded)"
        rows.append(Row(
            root=root_key,
            type=etype,
            node=node,
            path=rel,
            anchor=anchors.get(section.line_start, "") if section.level else "",
            heading=heading,
            title=title,
            slug=slug,
            body=body,
            source=rel,
        ))
    return rows


def document_rows(graph: Graph, doc: Document) -> list[Row]:
    return rows_for(doc.root, doc.path, graph, doc.type, doc.superseded, doc.name)


def book_texts(graph: Graph, notice: Callable[[str], None]) -> Iterator[tuple[str, str | None]]:
    """Each service book the graph root reads, with the text `ostler book index` keeps for it, or None when it fails to load."""
    from ostler.book.index import book_modules, text_of

    root = book_root(graph, notice)
    if root is None:
        return
    _, names, _ = book_modules(str(graph.root))
    if root not in sys.path:
        sys.path.insert(0, root)
    for name in names:
        try:
            text = text_of(root, name)
        except (Exception, SystemExit) as exc:
            notice(f"skipped {name}: {exc}")
            text = None
        yield name, text
