"""Case classification buckets, readable case tables, and per-service trust summaries."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.conditions import CaseTarget, StateValue
from ostler.servicebook.states import Condition, From, Group, UNREACHABLE, declared

APART = "described, not tested directly"
UNSEEN_NOWHERE = "Unseen (proven nowhere)"

type Key = tuple[str, str]
type Bucket = tuple[str, str | None]


@dataclass(frozen=True)
class ValidationRow:
    """One single-field violation row evaluated outside the Cartesian product."""

    field_name: str
    violation: str
    kind: str
    outcome: str


@dataclass(frozen=True)
class TrustCounts:
    service: str
    module: str
    stamps_status: str
    playable: int
    unseen_proven: int
    unseen_unproven: int
    outage: int
    collapsed_calls: list[str]
    format_version: int


def names_of(groups: dict[Key, Group]) -> dict[Key, str]:
    """Each thing that varies under its own name, with its element's when two share it."""
    plain = [name for _, name in groups]
    return {(owner, name): name if plain.count(name) == 1 else f"{owner}.{name}" for owner, name in groups}


def cell(group: Group, values: frozenset[str]) -> str:
    here = [name for name in group.names if name in values]
    if len(here) == len(group.names):
        return "any"
    if len(here) > 2 and len(group.names) - len(here) == 1:
        return f"any but {next(name for name in group.names if name not in values)}"
    return " or ".join(f"{name} ({', '.join(group.samples[name])})" if name in group.samples else name for name in here)


def row_bucket(
    element: Any,
    varied: dict[Key, Group],
    values: tuple[frozenset[str], ...],
    untested: Mapping[Key, set[str]],
    unseen_entries: list[words.Unseen] = [],
    value_buckets: Mapping[tuple[Key, str], Bucket] | None = None,
) -> Bucket:
    """Classify one case row into `(playable | unseen_proven | unseen_unproven | outage, proven_in)`."""
    chosen: dict[str, frozenset[str]] = {key[1]: vals for key, vals in zip(varied, values, strict=True)}
    for entry in unseen_entries:
        if entry.of is element:
            return ("unseen_proven", entry.proven_in) if entry.proven_in else ("unseen_unproven", None)
        if isinstance(entry.of, CaseTarget) and entry.of.element is element:
            if all(str(val) in chosen.get(name, frozenset()) for name, val in entry.of.as_dict().items()):
                return ("unseen_proven", entry.proven_in) if entry.proven_in else ("unseen_unproven", None)
    unseen_hit: Bucket | None = None
    outage_hit = False
    for (key, group), vals in zip(varied.items(), values, strict=True):
        if isinstance(group, Condition):
            if all(isinstance(group.bindings.get(v), words.Unseen) for v in vals):
                proofs = [group.bindings[v] for v in vals]
                proven = next((p.proven_in for p in proofs if p.proven_in), None)
                unseen_hit = ("unseen_proven", proven) if proven else ("unseen_unproven", None)
                continue
        for entry in unseen_entries:
            if isinstance(entry.of, StateValue):
                owner = getattr(entry.of.owner, "owner", None) or entry.of.owner
                if owner in group.links and vals <= {entry.of.name}:
                    unseen_hit = ("unseen_proven", entry.proven_in) if entry.proven_in else ("unseen_unproven", None)
        if value_buckets:
            matched = [value_buckets[key, v] for v in vals if (key, v) in value_buckets]
            if matched and all(b[0] != "playable" for b in matched):
                first = matched[0]
                if first[0] == "outage":
                    outage_hit = True
                else:
                    unseen_hit = first
                continue
        if not (vals - untested.get(key, set())):
            outage_hit = True
    if outage_hit:
        return ("outage", None)
    if unseen_hit is not None:
        return unseen_hit
    return ("playable", None)


def bucket_heading(bucket: Bucket) -> str:
    kind, proven = bucket
    if kind == "unseen_proven" and proven:
        return f"Unseen (proven in {proven})"
    if kind == "unseen_unproven":
        return UNSEEN_NOWHERE
    return APART


def collapse_notes(reader: Any, element: Any) -> list[str]:
    """Summarize any collapsed cross-book `From(Op, collapse=...)` declarations on the chain."""
    notes: list[str] = []
    for each in reader.chain(element):
        for name, decl in declared(each).items():
            if isinstance(decl, From) and decl.collapse:
                target = reader.library.find(decl.element)
                home = reader.library.home(target)
                parts = [f"{b}=({', '.join(str(x) for x in vals)})" for b, vals in decl.collapse.items()]
                unseen_count = sum(1 for u in home.unseen if u.of is target or (isinstance(u.of, CaseTarget) and u.of.element is target))
                suffix = f", {unseen_count} unseen" if unseen_count else ""
                notes.append(f"collapsed {each.__name__}.{name} -> {home.service.name}.{target.__name__} [{'; '.join(parts)}{suffix}]")
    return notes


def render_listing(
    found: Any,
    address: str,
    untested: Mapping[Key, set[str]],
    *,
    unseen_entries: list[words.Unseen] | None = None,
    value_buckets: Mapping[tuple[Key, str], Bucket] | None = None,
    validation_rows: Iterable[ValidationRow] = (),
    notes: Iterable[str] = (),
) -> str:
    """Render one element's cases table with separated playable, Unseen, outage, and validation sections."""
    unseen_list = unseen_entries or []
    names = names_of({**found.varied, **found.held})
    head = [names[key] for key in found.varied]
    body = [[cell(group, values) for group, values in zip(found.varied.values(), row.values, strict=True)] for row in found.rows]
    wide = [max(len(line[at]) for line in [head, *body]) for at in range(len(head))]
    apart = "1 case" if len(found.rows) == 1 else f"{len(found.rows)} cases from {found.total} combinations"
    lines = [f"{found.element.__name__}  {address}  ({apart})"]
    if found.held:
        lines.append("  held: " + ", ".join(f"{names[key]} {group.names[0]}" for key, group in found.held.items()))
    for note in notes:
        lines.append(f"  {note}")
    drawn = [
        "  " + "  ".join([*(text.ljust(size) for text, size in zip(line, wide, strict=True)), outcome])
        for line, outcome in [(head, "what comes out"), *zip(body, [row.outcome for row in found.rows], strict=True)]
    ]
    buckets = [
        row_bucket(found.element, found.varied, row.values, untested, unseen_list, value_buckets)
        for row in found.rows
    ]
    if head:
        lines.append(drawn[0])
    for line, bucket in zip(drawn[1:], buckets, strict=True):
        if bucket[0] == "playable":
            lines.append(line)
    grouped: dict[Bucket, list[str]] = defaultdict(list)
    for line, bucket in zip(drawn[1:], buckets, strict=True):
        if bucket[0] != "playable":
            grouped[bucket].append(line)
    order = {"unseen_proven": 0, "unseen_unproven": 1, "outage": 2}
    for bucket in sorted(grouped, key=lambda b: (order.get(b[0], 9), b[1] or "")):
        lines.append(f"  {bucket_heading(bucket)}")
        lines.extend(grouped[bucket])
    val_rows = list(validation_rows)
    if val_rows:
        by_outcome: dict[str, list[ValidationRow]] = defaultdict(list)
        for vrow in val_rows:
            by_outcome[vrow.outcome].append(vrow)
        lines.append("  field validation (one at a time against valid defaults)")
        for outcome, items in by_outcome.items():
            for vrow in items:
                lines.append(f"    {vrow.field_name}: {vrow.violation}  {outcome}")
    return "\n".join(lines)


def format_trust_summary(items: list[TrustCounts]) -> str:
    """Format the repository-wide per-service trust summary printed at the top of `cases`."""
    lines = ["Trust summary"]
    for item in items:
        fmt = f"format={item.format_version}"
        counts = (
            f"playable {item.playable}, "
            f"unseen(tested) {item.unseen_proven}, "
            f"unseen(unproven) {item.unseen_unproven}, "
            f"outages {item.outage}"
        )
        lines.append(f"  {item.service} ({fmt}, STAMPS: {item.stamps_status}): {counts}")
        for note in item.collapsed_calls:
            lines.append(f"    {note}")
    return "\n".join(lines)


def collapse_value_buckets(
    reader: Any,
    element: Any,
    routes: Any,
) -> dict[tuple[Key, str], Bucket]:
    """Derive bucket classifications for collapsed `From(Op, collapse=...)` bucket names."""
    result: dict[tuple[Key, str], Bucket] = {}
    for each in reader.chain(element):
        for name, decl in declared(each).items():
            if not (isinstance(decl, From) and decl.collapse):
                continue
            target = reader.library.find(decl.element)
            home = reader.library.home(target)
            target_cases = reader.cases(target) if getattr(target, "result", None) is not None else None
            target_untested = routes.untested(target) if target_cases is not None else {}
            for bucket_name, mapped in decl.collapse.items():
                if all(item == UNREACHABLE for item in mapped):
                    result[(each.__name__, name), bucket_name] = ("outage", None)
                    continue
                if target_cases is None:
                    continue
                matched_buckets: set[Bucket] = set()
                for row in target_cases.rows:
                    out = row.out[0]
                    code = getattr(out, "code", None)
                    case_name = getattr(out, "case_name", None)
                    if case_name in mapped or code in mapped or str(code) in mapped:
                        matched_buckets.add(
                            row_bucket(target, target_cases.varied, row.values, target_untested, home.unseen)
                        )
                if len(matched_buckets) == 1:
                    result[(each.__name__, name), bucket_name] = next(iter(matched_buckets))
                elif matched_buckets and all(b[0] != "playable" for b in matched_buckets):
                    result[(each.__name__, name), bucket_name] = sorted(matched_buckets)[0]
    return result
