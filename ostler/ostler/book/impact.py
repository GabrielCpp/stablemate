"""Cross-book QA surface analysis over a DependencyGraph.

Given a seed book and optional element names (or changed elements from a git
diff), walks the DependencyGraph cycle-safely in both directions:
- upstream (consumers impacted by a change to the seed, including callers and
  event hearers), projected onto runnable `--only` calls, journeys, and
  `ostler book run` commands;
- downstream (providers the seed depends on, including third-party books).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, cast

from ostler.book.errors import BookError
from ostler.book.played import carriers
from ostler.book.reach import arrivals
from ostler.book.search import actions_of
from ostler.book.service import Service
from ostler.book.systemgraph import DependencyGraph, Edge, assemble
from ostler.book.touching import touches


@dataclass(frozen=True)
class BookImpact:
    """One dependent book affected by a change to the seed."""

    book: str
    book_kind: str
    elements: tuple[str, ...]
    only: tuple[str, ...]
    journeys: tuple[str, ...]
    paths: tuple[str, ...]
    command: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "book": self.book,
            "book_kind": self.book_kind,
            "elements": list(self.elements),
            "only": list(self.only),
            "journeys": list(self.journeys),
            "paths": list(self.paths),
            "command": self.command,
        }


@dataclass(frozen=True)
class DownstreamDep:
    """One provider book that the seed depends on directly or transitively."""

    book: str
    book_kind: str
    elements: tuple[str, ...]
    paths: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "book": self.book,
            "book_kind": self.book_kind,
            "elements": list(self.elements),
            "paths": list(self.paths),
        }


@dataclass(frozen=True)
class ImpactReport:
    """Complete upstream and downstream QA surface for a change seed."""

    seed_book: str
    seed_elements: tuple[str, ...]
    upstream: tuple[BookImpact, ...]
    downstream: tuple[DownstreamDep, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "seed_book": self.seed_book,
            "seed_elements": list(self.seed_elements),
            "upstream": [item.as_dict() for item in self.upstream],
            "downstream": [item.as_dict() for item in self.downstream],
        }


def _known_elements(module: str, service: Service[Any]) -> dict[str, tuple[str, type]]:
    found: dict[str, tuple[str, type]] = {}
    for ep in service.endpoints:
        found[ep.__name__] = ("endpoint", ep)
    for action in actions_of(service, module):
        found.setdefault(action.__name__, ("action", action))
    for screen in service.screens:
        found[screen.__name__] = ("screen", screen)
    for interaction in service.interactions:
        found[interaction.__name__] = ("interaction", interaction)
    for event in service.events:
        found[event.__name__] = ("event", event)
    for outside in service.outside:
        found[outside.__name__] = ("outside", outside)
    for record in service.records:
        found[record.__name__] = ("record", record)
    for router in service.routers:
        found[router.__name__] = ("router", router)
    for runtime in service.runtimes:
        found[runtime.__name__] = ("runtime", runtime)
    for resource in service.resources:
        found[resource.__name__] = ("resource", resource)
    return found


def _expand_internal_upstream(module: str, service: Service[Any], element: str) -> list[tuple[str, str]]:
    """Internal carriers inside one book that become impacted when `element` is impacted."""
    out: list[tuple[str, str]] = []
    for ep in service.endpoints:
        if ep.carries is not None and ep.carries.__name__ == element:
            out.append((ep.__name__, "carried by"))
    for interaction in service.interactions:
        if interaction.carries is not None and interaction.carries.__name__ == element:
            out.append((interaction.__name__, "carried by"))
        if interaction.screen is not None and interaction.screen.__name__ == element:
            out.append((interaction.__name__, "on screen"))
    for outside in service.outside:
        if outside.carries is not None and outside.carries.__name__ == element:
            out.append((outside.__name__, "arranged by"))
    return out


def _expand_internal_downstream(module: str, service: Service[Any], element: str) -> list[tuple[str, str]]:
    """Internal actions inside one book that `element` executes when looking downstream."""
    out: list[tuple[str, str]] = []
    for ep in service.endpoints:
        if ep.__name__ == element and ep.carries is not None:
            out.append((ep.carries.__name__, "carries"))
    for interaction in service.interactions:
        if interaction.__name__ == element:
            if interaction.carries is not None:
                out.append((interaction.carries.__name__, "carries"))
            if interaction.screen is not None:
                out.append((interaction.screen.__name__, "on screen"))
    return out


def _directed_dependency(edge: Edge) -> tuple[tuple[str, str], tuple[str, str], str]:
    """Return `(provider, consumer, label)` for one graph edge.

    When `provider` changes, `consumer` is impacted upstream.
    """
    if edge.kind == "event":
        return (
            (edge.source_book, edge.source_element),
            (edge.target_book, edge.target_element),
            f"event {edge.call}",
        )
    if edge.kind == "runtime":
        return (
            (edge.source_book, edge.source_element),
            (edge.target_book, edge.target_element),
            f"runtime {edge.call}",
        )
    return (
        (edge.target_book, edge.target_element),
        (edge.source_book, edge.source_element),
        f"{edge.kind} {edge.call}",
    )


def _seed_nodes(graph: DependencyGraph, seed_book: str, elements: tuple[str, ...]) -> list[tuple[str, str]]:
    node = graph.books.get(seed_book)
    if node is None:
        raise BookError(f"{seed_book} is not in the dependency graph")
    known = _known_elements(seed_book, node.service)
    if not elements:
        starts = [(seed_book, name) for name in known]
        for edge in graph.edges:
            if edge.source_book == seed_book:
                starts.append((seed_book, edge.source_element))
            if edge.target_book == seed_book:
                starts.append((seed_book, edge.target_element))
        return list(dict.fromkeys(starts))
    unknown = [name for name in elements if name not in known]
    if unknown:
        available = ", ".join(sorted(known)) or "none"
        raise BookError(f"{seed_book} has no element {', '.join(unknown)}; known: {available}")
    starts = [(seed_book, name) for name in elements]
    for name in elements:
        kind, cls = known[name]
        carried = getattr(cls, "carries", None)
        if kind == "endpoint" and carried is not None:
            starts.append((seed_book, carried.__name__))
        elif kind == "action":
            for carrier_name, _ in _expand_internal_upstream(seed_book, node.service, name):
                starts.append((seed_book, carrier_name))
        elif kind == "event":
            for action in actions_of(node.service, seed_book):
                if cls in action.emits:
                    starts.append((seed_book, action.__name__))
    return list(dict.fromkeys(starts))


def _project_book(
    module: str,
    service: Service[Any],
    book_kind: str,
    reached_elements: list[str],
    paths: list[str],
) -> BookImpact:
    known = _known_elements(module, service)
    only: set[str] = set()
    for elem in reached_elements:
        entry = known.get(elem)
        if entry is None:
            continue
        kind, cls = entry
        if kind in ("endpoint", "interaction", "outside"):
            only.add(elem)
        elif kind == "action":
            direct, outside = carriers(service, elem)
            only.update(direct)
            only.update(outside)
        elif kind == "screen":
            only.update(i.__name__ for i in service.interactions if i.screen is cls)
            only.update(i.__name__ for i in arrivals(service, cast(Any, cls)))
    valid_only = {e.__name__ for e in (*service.endpoints, *service.interactions, *service.outside, *service.routers, *service.runtimes, *service.resources)}
    selected_only = sorted(only & valid_only)
    journeys = [j.title() for j in service.journeys if selected_only and touches(service, j, frozenset(selected_only))]
    if book_kind == "third_party":
        command = ""
    elif selected_only:
        command = f"ostler book run {module} --only {','.join(selected_only)}"
    elif journeys:
        command = f"ostler book run {module} --partial {' '.join(f'--journey {t!r}' for t in journeys)}"
    else:
        command = f"ostler book run {module}"
    return BookImpact(
        book=module,
        book_kind=book_kind,
        elements=tuple(sorted(dict.fromkeys(reached_elements))),
        only=tuple(selected_only),
        journeys=tuple(journeys),
        paths=tuple(dict.fromkeys(paths)),
        command=command,
    )


def compute_impact(
    graph: DependencyGraph,
    seed_book: str,
    elements: tuple[str, ...] = (),
) -> ImpactReport:
    """Compute cycle-safe upstream (impacted consumers) and downstream (required providers) QA surface."""
    starts = _seed_nodes(graph, seed_book, elements)
    upstream_adj: dict[tuple[str, str], list[tuple[tuple[str, str], str]]] = {}
    downstream_adj: dict[tuple[str, str], list[tuple[tuple[str, str], str]]] = {}
    for edge in graph.edges:
        provider, consumer, label = _directed_dependency(edge)
        upstream_adj.setdefault(provider, []).append((consumer, label))
        downstream_adj.setdefault(consumer, []).append((provider, label))

    up_visited: dict[tuple[str, str], str] = {s: f"{s[0]}:{s[1]}" for s in starts}
    up_queue: deque[tuple[str, str]] = deque(starts)
    while up_queue:
        curr = up_queue.popleft()
        curr_path = up_visited[curr]
        for nxt, label in upstream_adj.get(curr, ()):
            if nxt not in up_visited:
                up_visited[nxt] = f"{curr_path} <- {label} <- {nxt[0]}:{nxt[1]}"
                up_queue.append(nxt)
        node = graph.books.get(curr[0])
        if node is not None:
            for internal_name, rel in _expand_internal_upstream(curr[0], node.service, curr[1]):
                nxt = (curr[0], internal_name)
                if nxt not in up_visited:
                    up_visited[nxt] = f"{curr_path} <- {rel} <- {nxt[0]}:{nxt[1]}"
                    up_queue.append(nxt)

    by_up_book: dict[str, tuple[list[str], list[str]]] = {}
    for (mod, elem), path_str in up_visited.items():
        if mod == seed_book:
            continue
        elems, paths = by_up_book.setdefault(mod, ([], []))
        elems.append(elem)
        paths.append(path_str)

    upstream: list[BookImpact] = []
    for mod in sorted(by_up_book):
        node = graph.books[mod]
        elems, paths = by_up_book[mod]
        upstream.append(_project_book(mod, node.service, node.kind, elems, paths))

    down_visited: dict[tuple[str, str], str] = {s: f"{s[0]}:{s[1]}" for s in starts}
    down_queue: deque[tuple[str, str]] = deque(starts)
    while down_queue:
        curr = down_queue.popleft()
        curr_path = down_visited[curr]
        for nxt, label in downstream_adj.get(curr, ()):
            if nxt not in down_visited:
                down_visited[nxt] = f"{curr_path} -> {label} -> {nxt[0]}:{nxt[1]}"
                down_queue.append(nxt)
        node = graph.books.get(curr[0])
        if node is not None:
            for internal_name, rel in _expand_internal_downstream(curr[0], node.service, curr[1]):
                nxt = (curr[0], internal_name)
                if nxt not in down_visited:
                    down_visited[nxt] = f"{curr_path} -> {rel} -> {nxt[0]}:{nxt[1]}"
                    down_queue.append(nxt)

    by_down_book: dict[str, tuple[list[str], list[str]]] = {}
    for (mod, elem), path_str in down_visited.items():
        if mod == seed_book:
            continue
        elems, paths = by_down_book.setdefault(mod, ([], []))
        elems.append(elem)
        paths.append(path_str)

    downstream: list[DownstreamDep] = []
    for mod in sorted(by_down_book):
        node = graph.books[mod]
        elems, paths = by_down_book[mod]
        downstream.append(DownstreamDep(
            book=mod,
            book_kind=node.kind,
            elements=tuple(sorted(dict.fromkeys(elems))),
            paths=tuple(dict.fromkeys(paths)),
        ))

    return ImpactReport(
        seed_book=seed_book,
        seed_elements=elements,
        upstream=tuple(upstream),
        downstream=tuple(downstream),
    )


def format_impact(report: ImpactReport) -> list[str]:
    seed_label = f"{report.seed_book} ({', '.join(report.seed_elements)})" if report.seed_elements else report.seed_book
    lines = [f"impact: {seed_label}"]
    if report.upstream:
        lines.append(f"upstream impacted books ({len(report.upstream)}):")
        for item in report.upstream:
            tag = f" [{item.book_kind}]" if item.book_kind == "third_party" else ""
            lines.append(f"  {item.book}{tag}")
            lines.append(f"    elements: {', '.join(item.elements)}")
            if item.only:
                lines.append(f"    only: {', '.join(item.only)}")
            if item.journeys:
                lines.append(f"    journeys: {', '.join(item.journeys)}")
            for p in item.paths:
                lines.append(f"    path: {p}")
            if item.command:
                lines.append(f"    run: {item.command}")
    else:
        lines.append("upstream impacted books: none")
    if report.downstream:
        lines.append(f"downstream dependencies ({len(report.downstream)}):")
        for dep in report.downstream:
            tag = f" [{dep.book_kind}]" if dep.book_kind == "third_party" else ""
            lines.append(f"  {dep.book}{tag}: {', '.join(dep.elements)}")
            for p in dep.paths:
                lines.append(f"    path: {p}")
    else:
        lines.append("downstream dependencies: none")
    return lines


def dependent_books_for(
    service: Service[Any],
    module: str,
    plan: str,
    chains: list[Any],
    only: list[str],
) -> list[dict[str, Any]]:
    """Compute upstream impacted book dicts for `ostler book affected`."""
    if not module or plan not in ("partial", "whole"):
        return []
    whole = plan == "whole"
    known = _known_elements(module, service)
    valid = tuple(sorted({*(c.element for c in chains), *only} & set(known)))
    if not whole and not valid:
        return []
    report = compute_impact(assemble(module, service), module, () if whole else valid)
    return [item.as_dict() for item in report.upstream]


def format_dependent_books(dependent_books: list[dict[str, Any]]) -> list[str]:
    if not dependent_books:
        return []
    lines = [f"dependent books ({len(dependent_books)}):"]
    for dep in dependent_books:
        lines.append(f"  {dep['book']}: {', '.join(dep['elements'])}")
        lines += [f"    path: {p}" for p in dep["paths"]]
        if dep["command"]:
            lines.append(f"    run: {dep['command']}")
    return lines
