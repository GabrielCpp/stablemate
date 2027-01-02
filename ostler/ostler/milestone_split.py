"""Mechanical lossless-split verification (`check_split`) and live amendment impact (`milestone_impact`)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ostler import milestone_registry, product_gc
from ostler._vendor.stablemate_core import books
from ostler.milestone_parity import changed_target_units, check_final_parity
from ostler.milestone_target import (
    TARGET_DIR,
    TargetUnits,
    expand_target_entry,
    expand_target_pattern,
    extract_target_units,
    has_target,
)
from ostler.model import Graph, Milestone, read_doc
from ostler.select import is_done
from ostler.servicebook.loading import BookError


@dataclass(frozen=True)
class SplitReport:
    """Result of mechanically checking a milestone's stories against its `target/` units."""

    milestone: str
    ok: bool
    manual_steps: int
    feature_sections: int
    mockup_units: int
    story_count: int
    errors: tuple[str, ...] = ()
    drift: tuple[str, ...] = ()
    system_sections: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "milestone": self.milestone,
            "ok": self.ok,
            "manual_steps": self.manual_steps,
            "feature_sections": self.feature_sections,
            "system_sections": self.system_sections,
            "mockup_units": self.mockup_units,
            "story_count": self.story_count,
            "errors": list(self.errors),
            "drift": list(self.drift),
        }


@dataclass(frozen=True)
class ImpactReport:
    """Story-level impact of amending units inside a milestone's `target/` directory."""

    milestone: str
    unaffected_done: tuple[str, ...] = ()
    affected_done: dict[str, list[str]] = field(default_factory=dict)
    unaffected_pending: tuple[str, ...] = ()
    affected_pending: dict[str, list[str]] = field(default_factory=dict)
    amendment_units: tuple[str, ...] = ()
    ok: bool = True
    error: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "milestone": self.milestone,
            "ok": self.ok,
            "error": self.error,
            "unaffected_done": list(self.unaffected_done),
            "affected_done": self.affected_done,
            "unaffected_pending": list(self.unaffected_pending),
            "affected_pending": self.affected_pending,
            "amendment_units": list(self.amendment_units),
        }


@dataclass(frozen=True)
class _StoryRec:
    key: str
    epic: str
    slug: str
    eid: str
    delivers: tuple[str, ...]
    dependencies: tuple[str, ...]
    done: bool


def _milestone_stories(graph: Graph, milestone: Milestone) -> list[_StoryRec]:
    """Each story of *milestone* in epic order."""
    found: list[_StoryRec] = []
    for epic_name in milestone.epics:
        epic = graph.epic_by_ref(epic_name)
        if epic is None:
            continue
        for story in epic.stories:
            if story.story_md is None or not story.story_md.is_file():
                continue
            doc = read_doc(story.story_md)
            raw = (doc.frontmatter or {}).get("delivers")
            delivers = tuple(str(x).strip() for x in raw if str(x).strip()) if isinstance(raw, list) else ()
            found.append(
                _StoryRec(
                    key=f"{epic.name}/{story.slug}",
                    epic=epic.name,
                    slug=story.slug,
                    eid=story.eid or "",
                    delivers=delivers,
                    dependencies=tuple(story.dependencies),
                    done=is_done(story.status),
                )
            )
    return found


def _build_dep_graph(stories: list[_StoryRec]) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Resolve story dependencies by EID, same-epic slug, unique slug, or `epic/slug`."""
    by_eid: dict[str, str] = {s.eid: s.key for s in stories if s.eid}
    by_epic_slug: dict[tuple[str, str], str] = {(s.epic, s.slug): s.key for s in stories}
    by_slug: dict[str, list[str]] = {}
    for s in stories:
        by_slug.setdefault(s.slug, []).append(s.key)
    label_of: dict[str, str] = {
        s.key: (s.slug if len(by_slug[s.slug]) == 1 else s.key) for s in stories
    }

    def resolve(epic: str, dep: str) -> str | None:
        if dep in by_eid:
            return by_eid[dep]
        if (epic, dep) in by_epic_slug:
            return by_epic_slug[(epic, dep)]
        if "/" in dep:
            e, s = dep.split("/", 1)
            if (e, s) in by_epic_slug:
                return by_epic_slug[(e, s)]
        matches = by_slug.get(dep, [])
        return matches[0] if len(matches) == 1 else None

    deps_of: dict[str, list[str]] = {}
    for s in stories:
        resolved = [target for dep in s.dependencies if (target := resolve(s.epic, dep)) is not None]
        deps_of[s.key] = resolved
    return deps_of, label_of


def _find_cycles(deps_of: dict[str, list[str]], label_of: dict[str, str]) -> list[str]:
    """Detect every dependency cycle in *deps_of* via 3-color DFS."""
    state: dict[str, int] = {}
    stack: list[str] = []
    reported: set[frozenset[str]] = set()
    errors: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in deps_of.get(node, ()):
            st = state.get(nxt, 0)
            if st == 1:
                cycle = [*stack[stack.index(nxt):], nxt]
                sig = frozenset(cycle[:-1])
                if sig not in reported:
                    reported.add(sig)
                    errors.append("dependency cycle: " + " -> ".join(label_of[k] for k in cycle))
            elif st == 0:
                visit(nxt)
        stack.pop()
        state[node] = 2

    for key in deps_of:
        if state.get(key, 0) == 0:
            visit(key)
    return errors


def check_split(
    graph: Graph,
    milestone_name: str,
    *,
    final: bool = False,
    including_delivered: bool = False,
) -> SplitReport:
    """Mechanically prove zero-loss coverage, zero duplicate manual steps, and valid step-prefix DAG ordering."""
    milestone = graph.milestone_by_name(milestone_name)
    if milestone is None:
        return SplitReport(milestone_name, False, 0, 0, 0, 0, (f"no milestone '{milestone_name}'",))
    if milestone.status == "delivered" and not including_delivered:
        return SplitReport(
            milestone.name,
            False,
            0,
            0,
            0,
            0,
            (f"milestone '{milestone.name}' is already delivered; pass --including-delivered to check it",),
        )
    folder = milestone.path.parent
    use_registry = bool(milestone_registry.registered_materials(milestone))
    if not use_registry and not has_target(folder):
        return SplitReport(milestone.name, False, 0, 0, 0, 0, (f"milestone '{milestone.name}' has no registered `materials:` or `target/` folder",))

    try:
        units = milestone_registry.extract_registered_units(graph, milestone) if use_registry else extract_target_units(folder)
    except BookError as exc:
        return SplitReport(milestone.name, False, 0, 0, 0, 0, (str(exc),))

    stories = _milestone_stories(graph, milestone)
    deps_of, label_of = _build_dep_graph(stories)
    errors: list[str] = []
    drift: list[str] = []
    cov_ms: set[str] = set()
    cov_mr: set[str] = set()
    cov_fs: set[str] = set()
    cov_mk: set[str] = set()
    cov_ss: set[str] = set()
    step_owner: dict[tuple[str, str, int], str] = {}

    for rec in stories:
        lbl = label_of[rec.key]
        for entry in rec.delivers:
            if use_registry:
                if not entry.startswith(("manuals/", "features/", "systems/", "mockups/")):
                    continue
                ms, mr, fs, mk, ss, errs = milestone_registry.expand_registered_entry(entry, units)
            else:
                if not entry.startswith(f"{TARGET_DIR}/"):
                    continue
                ms, mr, fs, mk, ss, errs = expand_target_entry(entry, units)
            errors.extend(f"{lbl}: {e}" for e in errs)
            for key in sorted(ms):
                page_uc, num_s = key.rsplit(" step ", 1)
                page, code = page_uc.split("#", 1)
                slot = (page, code, int(num_s))
                if slot in step_owner and step_owner[slot] != rec.key:
                    prev_lbl = label_of[step_owner[slot]]
                    errors.append(f"duplicate manual step `{key}` claimed by '{prev_lbl}' and '{lbl}'")
                step_owner[slot] = rec.key
            cov_ms |= ms
            cov_mr |= mr
            cov_fs |= fs
            cov_mk |= mk
            cov_ss |= ss

    for label, expected, got in (
        ("manual step", units.manual_steps, cov_ms),
        ("manual removal", units.manual_removals, cov_mr),
        ("feature section", units.feature_sections, cov_fs),
        ("system section", units.system_sections, cov_ss),
        ("mockup unit", units.mockup_units, cov_mk),
    ):
        for missing in sorted(expected - got):
            errors.append(f"missing {label}: `{missing}`")

    errors.extend(_find_cycles(deps_of, label_of))

    def depends_on(later: str, earlier: str) -> bool:
        seen: set[str] = set()
        stack = list(deps_of.get(later, ()))
        while stack:
            cur = stack.pop()
            if cur == earlier:
                return True
            if cur not in seen and cur in deps_of:
                seen.add(cur)
                stack.extend(deps_of[cur])
        return False

    for (page, code, num), owner in sorted(step_owner.items()):
        if num > 1 and (page, code, num - 1) in step_owner:
            prev = step_owner[(page, code, num - 1)]
            if prev != owner and not depends_on(owner, prev):
                errors.append(
                    f"prefix order: `{page}#{code} step {num}` ({label_of[owner]}) must depend on `step {num - 1}` ({label_of[prev]})"
                )

    if final:
        if use_registry:
            errors.extend(f.message for f in product_gc.doctor_findings(graph) if f.code == "gc-pending-expiry")
        else:
            sys_roots: list[Path] = [books.systems_home(graph.code)] if graph.code is not None else []
            parity_errors, drift = check_final_parity(folder, system_roots=sys_roots)
            errors.extend(parity_errors)

    return SplitReport(
        milestone=milestone.name,
        ok=not errors,
        manual_steps=len(units.manual_steps) + len(units.manual_removals),
        feature_sections=len(units.feature_sections),
        mockup_units=len(units.mockup_units),
        story_count=len(stories),
        errors=tuple(errors),
        drift=tuple(drift),
        system_sections=len(units.system_sections),
    )


def milestone_impact(
    graph: Graph,
    milestone_name: str,
    changed_units: Iterable[str] | None = None,
    *,
    run_branch: str = "",
) -> ImpactReport:
    """Classify `DONE` and `PENDING` stories when target units are amended mid-milestone."""
    milestone = graph.milestone_by_name(milestone_name)
    if milestone is None:
        return ImpactReport(milestone_name, ok=False, error=f"no milestone '{milestone_name}'")
    folder = milestone.path.parent
    try:
        units = extract_target_units(folder) if has_target(folder) else TargetUnits()
    except BookError as exc:
        return ImpactReport(milestone.name, ok=False, error=str(exc))

    raw_changed: list[str] = [u.strip() for u in (changed_units or ()) if u.strip()]
    if run_branch:
        if not has_target(folder):
            return ImpactReport(milestone.name, ok=False, error=f"milestone '{milestone.name}' has no `target/` folder")
        detected, err = changed_target_units(folder, run_branch)
        if err:
            return ImpactReport(milestone.name, ok=False, error=err)
        raw_changed.extend(detected)

    wanted: set[str] = set()
    wanted_bases: set[str] = set()
    for item in raw_changed:
        expanded, bases = expand_target_pattern(item, units)
        wanted |= expanded
        wanted_bases |= bases

    unaffected_done: list[str] = []
    affected_done: dict[str, list[str]] = {}
    unaffected_pending: list[str] = []
    affected_pending: dict[str, list[str]] = {}
    amendment: set[str] = set()
    claimed: set[str] = set()

    for rec in _milestone_stories(graph, milestone):
        owned: set[str] = set()
        owned_bases: set[str] = set()
        for entry in rec.delivers:
            if not entry.startswith(f"{TARGET_DIR}/"):
                continue
            expanded, bases = expand_target_pattern(entry, units)
            owned |= expanded
            owned_bases |= bases
        hits_set: set[str] = set(owned & wanted)
        for w in wanted:
            if w in wanted_bases and any(o.startswith(f"{w} step ") for o in owned):
                hits_set.add(w)
            elif any(w.startswith(f"{b} step ") for b in owned_bases):
                hits_set.add(w)
        hits = sorted(hits_set)
        claimed |= hits_set
        if rec.done:
            if hits:
                affected_done[rec.slug] = hits
                amendment |= hits_set
            else:
                unaffected_done.append(rec.slug)
        else:
            if hits:
                affected_pending[rec.slug] = hits
            else:
                unaffected_pending.append(rec.slug)

    amendment |= wanted - claimed
    return ImpactReport(
        milestone=milestone.name,
        unaffected_done=tuple(unaffected_done),
        affected_done=affected_done,
        unaffected_pending=tuple(unaffected_pending),
        affected_pending=affected_pending,
        amendment_units=tuple(sorted(amendment)),
    )
