"""The inputs an endpoint's Go handler decides on that the book's rules and actions never read, and the request fields
the code and the book's request disagree on. A rule's predicate and an action's reduce are functions, so what they read is
traced: each one runs over every scene of the book on a recording stand-in for the request, the state and the caller."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ostler.book.cast import SOLE
from ostler.book.decisioncover import Gap, Probe, Reads, normal, scene_models
from ostler.book.godecisions import reading
from ostler.book.publishes import call_graph, module_of
from ostler.book.sources import file_of, symbol_of, traced_in


@dataclass(frozen=True)
class Disagreement:
    endpoint: str
    field: str
    path: str
    line: int
    code: bool


def trace(function: Any, action: Any, model: Any, reads: Reads) -> None:
    try:
        request = action.accept() if action.accept is not None else None
    except Exception:
        request = None
    try:
        function(Probe(request, reads, "request", True), Probe(model, reads), Probe(SOLE, reads, "caller", True))
    except Exception:
        return


def action_reads(action: Any, models: list[Any]) -> Reads:
    """What the action's rules, their refusal effects and its reduce read, over every model."""
    reads = Reads()
    if action is None:
        return reads
    for model in models:
        for rule in getattr(action, "rules", ()):
            for function in (rule.broken_when, rule.does):
                if function is not None:
                    trace(function, action, model, reads)
        trace(action.reduce, action, model, reads)
    return reads


def requested(endpoint: Any) -> dict[str, str]:
    """The request fields the book declares for the call, by normalized name."""
    out: dict[str, str] = {}
    for part in (getattr(endpoint, "body", None), getattr(endpoint, "params", None), getattr(endpoint, "query", None)):
        for name in getattr(part, "fields", {}) or {}:
            out[normal(name)] = name
    return out


def handlers(endpoint: Any, member: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for pointer in getattr(endpoint, "source", ()):
        traced = traced_in(pointer, member)
        if traced is not None and file_of(traced).endswith(".go") and symbol_of(traced):
            found.append((file_of(traced), symbol_of(traced) or ""))
    return found


def graph(service: Any, app_root: str) -> list[str]:
    roots = tuple(r for r in service.app.roots if any(Path(app_root, r).rglob("*.go")))
    return call_graph(app_root, roots)[0] if roots and module_of(app_root) else []


def endpoint_findings(service: Any, app_root: str) -> tuple[list[Gap], list[Disagreement]]:
    """The inputs each Go endpoint decides on that no traced rule or action reads, and the request fields in dispute."""
    member = Path(app_root).name
    wanted = [(e, h) for e in getattr(service, "endpoints", ()) if (h := handlers(e, member))]
    if not wanted or service.app is None:
        return [], []
    lines, models = graph(service, app_root), scene_models(service)
    readers = tuple(getattr(service.app, "flag_readers", ()))
    gaps: set[Gap] = set()
    disputes: set[Disagreement] = set()
    for endpoint, pointers in wanted:
        found = reading(app_root, pointers, readers, lines)
        reads = action_reads(getattr(endpoint, "carries", None), models)
        for decision in found.decisions:
            gaps |= {Gap(endpoint.__name__, one, decision.path, decision.line) for one in decision.inputs if not reads.covers(one)}
        book = requested(endpoint)
        for key, (name, path, line) in found.requests.items():
            if normal(key) not in book:
                disputes.add(Disagreement(endpoint.__name__, name, path, line, True))
        if found.handled and not found.escaped:
            seen = {normal(k) for k in found.requests}
            disputes |= {Disagreement(endpoint.__name__, name, "", 0, False) for key, name in book.items() if key not in seen}
    return sorted(gaps, key=lambda g: (g.screen, g.path, g.line, g.input)), sorted(disputes, key=lambda d: (d.endpoint, d.code, d.field))


def endpoint_lines(gaps: list[Gap], disputes: list[Disagreement]) -> list[str]:
    out: list[str] = []
    if gaps:
        out.append("\n## Inputs an endpoint decides on that the book does not model")
        out += [f"- {g.screen}: {g.input} at {g.path}:{g.line}" for g in gaps]
        out.append("  state each in a rule's predicate or an action's reduce the book reads, so a play reaches both outcomes")
    if disputes:
        out.append("\n## Request fields the code and the book's request disagree on")
        for d in disputes:
            out.append(f"- {d.endpoint}: {d.field} is read at {d.path}:{d.line} and the book's request omits it" if d.code
                       else f"- {d.endpoint}: {d.field} is in the book's request and no code reads it")
    return out
