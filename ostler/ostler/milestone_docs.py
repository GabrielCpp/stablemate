"""Root-crawling completeness check for milestone and system-design markdown trees."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path

from ostler import markdown, milestone_registry, milestone_target
from ostler.finding import Finding
from ostler.milestone_docs_links import (
    check_manual_use_case_links,
    is_manual,
    is_product_page,
    is_system_concept,
    is_system_root,
    iter_relative_links,
    rel_display,
    shape_and_contract,
    table_row_groups,
)
from ostler.model import Graph, Milestone

@dataclass(frozen=True)
class FeatureDocStatus:
    """Completeness verdict for one feature discovered by crawling from the root markdown."""

    name: str
    path: str
    reachable: bool
    manuals: tuple[str, ...]
    product_pages: tuple[str, ...]
    has_shape: bool
    contract_items: int

    @property
    def complete(self) -> bool:
        return (
            self.reachable
            and bool(self.manuals)
            and bool(self.product_pages)
            and self.has_shape
            and self.contract_items > 0
        )

    def missing(self) -> list[str]:
        gaps: list[str] = []
        if not self.reachable:
            gaps.append("unreachable from root")
        if not self.manuals:
            gaps.append("manual")
        if not self.product_pages:
            gaps.append("product page")
        if not self.has_shape:
            gaps.append("## Shape")
        if self.contract_items <= 0:
            gaps.append("public interface (## Contract)")
        return gaps

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "path": self.path,
            "reachable": self.reachable,
            "manuals": list(self.manuals),
            "product_pages": list(self.product_pages),
            "has_shape": self.has_shape,
            "contract_items": self.contract_items,
            "complete": self.complete,
            "missing": self.missing(),
        }


@dataclass(frozen=True)
class DocsCheckReport:
    """Result of crawling markdown links from a milestone or system-design root."""

    root: str
    milestone: str
    has_system_root: bool
    crawled_pages: int
    features: tuple[FeatureDocStatus, ...]
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.features) and all(f.complete for f in self.features)

    def to_dict(self) -> dict[str, object]:
        return {
            "root": self.root,
            "milestone": self.milestone,
            "ok": self.ok,
            "has_system_root": self.has_system_root,
            "crawled_pages": self.crawled_pages,
            "features": [f.to_dict() for f in self.features],
            "errors": list(self.errors),
        }


def _crawl(
    root: Path,
) -> tuple[set[Path], set[Path], dict[Path, set[Path]], dict[Path, set[Path]], list[set[Path]], list[str]]:
    visited: set[Path] = set()
    visited_html: set[Path] = set()
    outgoing: dict[Path, set[Path]] = {}
    incoming: dict[Path, set[Path]] = {}
    row_groups: list[set[Path]] = []
    errors: list[str] = []
    queue: deque[Path] = deque([root.resolve()])

    while queue:
        current = queue.popleft()
        if current in visited or not current.is_file():
            continue
        visited.add(current)
        row_groups.extend(table_row_groups(current))
        for href, target, lineno in iter_relative_links(current, suffixes=(".md", ".html")):
            if not target.is_file():
                kind = "mockup" if target.suffix == ".html" else "markdown"
                errors.append(f"{current.name}:{lineno}: broken {kind} link `{href}`")
                continue
            if target.suffix == ".html":
                visited_html.add(target)
                continue
            outgoing.setdefault(current, set()).add(target)
            incoming.setdefault(target, set()).add(current)
            if target not in visited:
                queue.append(target)
    return visited, visited_html, outgoing, incoming, row_groups, errors


def _neighbors(
    page: Path,
    outgoing: dict[Path, set[Path]],
    incoming: dict[Path, set[Path]],
    rows: list[set[Path]],
) -> set[Path]:
    linked = set(outgoing.get(page, set())) | set(incoming.get(page, set()))
    for row in rows:
        if page in row:
            linked |= row
    expanded = set(linked)
    for peer in linked:
        if is_product_page(peer) or is_manual(peer):
            expanded |= outgoing.get(peer, set())
            expanded |= incoming.get(peer, set())
    expanded.discard(page)
    return expanded


def _check_registered_reachability(
    milestone_folder: Path,
    resolved_root: Path,
    display_base: Path,
    visited: set[Path],
    visited_html: set[Path],
    systems_root: Path | None,
) -> list[str]:
    milestone_doc = milestone_folder / "milestone.md"
    if not milestone_doc.is_file():
        return []
    raw = (markdown.split(milestone_doc.read_text(encoding="utf-8")).frontmatter or {}).get("materials")
    if not isinstance(raw, list) or not raw:
        return []
    product_root = milestone_folder.resolve().parents[1]
    errors: list[str] = []
    for item in raw:
        entry = str(item).strip()
        if not entry:
            continue
        target = milestone_registry.resolve_material_path(
            entry, product_root=product_root, systems_root=systems_root
        )
        if target is None or not target.is_file():
            errors.append(f"{entry}: registered in milestone.md but missing on disk")
            continue
        reached = target in visited_html if target.suffix == ".html" else target in visited
        if not reached:
            errors.append(
                f"{entry}: registered in milestone.md but unreachable by following links from "
                f"`{rel_display(resolved_root, display_base)}`"
            )
    return errors


def check_docs_from_root(
    root: Path,
    *,
    base: Path | None = None,
    milestone_folder: Path | None = None,
    milestone_name: str = "",
    systems_root: Path | None = None,
) -> DocsCheckReport:
    """Crawl from *root* following markdown links and verify every feature's documentation triangle."""
    resolved_root = root.resolve()
    display_base = (base or resolved_root.parent).resolve()
    if not resolved_root.is_file():
        return DocsCheckReport(
            root=rel_display(resolved_root, display_base),
            milestone=milestone_name,
            has_system_root=False,
            crawled_pages=0,
            features=(),
            errors=(f"root markdown not found: {resolved_root}",),
        )

    visited, visited_html, outgoing, incoming, rows, errors = _crawl(resolved_root)
    for page in sorted(visited):
        if is_manual(page):
            errors.extend(check_manual_use_case_links(page, base=display_base))
    system_roots = {p for p in visited if is_system_root(p)}
    if is_system_root(resolved_root):
        system_roots.add(resolved_root)

    effective_systems = systems_root or (next(iter(sorted(system_roots))).parent if system_roots else None)
    if milestone_folder is not None:
        errors.extend(
            _check_registered_reachability(
                milestone_folder, resolved_root, display_base, visited, visited_html, effective_systems
            )
        )
        if milestone_target.has_target(milestone_folder):
            expected_target = (
                *milestone_target.target_manuals(milestone_folder),
                *milestone_target.target_features(milestone_folder),
                *milestone_target.target_systems(milestone_folder),
            )
            for target_file in expected_target:
                if target_file.resolve() not in visited:
                    errors.append(
                        f"{rel_display(target_file, display_base)}: unreachable by following links from "
                        f"`{rel_display(resolved_root, display_base)}`"
                    )

    feature_statuses: list[FeatureDocStatus] = []
    if system_roots:
        concept_pages: list[Path] = []
        for sys_root in sorted(system_roots):
            folder = sys_root.with_suffix("")
            if folder.is_dir():
                for candidate in sorted(folder.rglob("*.md")):
                    if is_system_concept(candidate.resolve(), system_roots):
                        concept_pages.append(candidate.resolve())
        for concept in concept_pages:
            reachable = concept in visited
            peers = _neighbors(concept, outgoing, incoming, rows) if reachable else set()
            manuals = tuple(sorted(rel_display(p, display_base) for p in peers if is_manual(p)))
            products = tuple(sorted(rel_display(p, display_base) for p in peers if is_product_page(p)))
            has_shape, contract_items = shape_and_contract(concept)
            status = FeatureDocStatus(
                name=concept.stem,
                path=rel_display(concept, display_base),
                reachable=reachable,
                manuals=manuals,
                product_pages=products,
                has_shape=has_shape,
                contract_items=contract_items,
            )
            feature_statuses.append(status)
            if not status.complete:
                errors.append(f"{status.path}: missing {', '.join(status.missing())}")
    elif milestone_folder is not None and milestone_target.has_target(milestone_folder):
        for feat in milestone_target.target_features(milestone_folder):
            resolved = feat.resolve()
            reachable = resolved in visited
            peers = _neighbors(resolved, outgoing, incoming, rows) if reachable else set()
            manuals = tuple(sorted(rel_display(p, display_base) for p in peers if is_manual(p)))
            has_shape, contract_items = shape_and_contract(resolved)
            status = FeatureDocStatus(
                name=resolved.stem,
                path=rel_display(resolved, display_base),
                reachable=reachable,
                manuals=manuals,
                product_pages=(rel_display(resolved, display_base),),
                has_shape=has_shape,
                contract_items=contract_items,
            )
            feature_statuses.append(status)
            if not status.complete:
                errors.append(f"{status.path}: missing {', '.join(status.missing())}")
    else:
        errors.append(f"{rel_display(resolved_root, display_base)}: no system design root or target features reached")

    return DocsCheckReport(
        root=rel_display(resolved_root, display_base),
        milestone=milestone_name,
        has_system_root=bool(system_roots),
        crawled_pages=len(visited),
        features=tuple(feature_statuses),
        errors=tuple(errors),
    )


def check_milestone_docs(graph: Graph, name: str, *, root_override: Path | None = None) -> DocsCheckReport:
    """Crawl a milestone (or explicit system-design root) and check feature documentation completeness."""
    sys_dir = milestone_registry.systems_dir(graph)
    if root_override is not None:
        return check_docs_from_root(root_override, base=graph.root, milestone_name=name, systems_root=sys_dir)
    milestone = graph.milestone_by_name(name)
    if milestone is None:
        return DocsCheckReport(
            root="",
            milestone=name,
            has_system_root=False,
            crawled_pages=0,
            features=(),
            errors=(f"no milestone '{name}' found",),
        )
    return check_docs_from_root(
        milestone.path,
        base=graph.root,
        milestone_folder=milestone.path.parent,
        milestone_name=milestone.name,
        systems_root=sys_dir,
    )


def doctor_findings(graph: Graph, milestone: Milestone) -> list[Finding]:
    """Emit `ostler doctor` findings for root-crawled documentation completeness of *milestone*."""
    report = check_docs_from_root(
        milestone.path,
        base=graph.root,
        milestone_folder=milestone.path.parent,
        milestone_name=milestone.name,
        systems_root=milestone_registry.systems_dir(graph),
    )
    findings: list[Finding] = []
    if not report.has_system_root:
        rel = rel_display(milestone.path, graph.root)
        findings.append(
            Finding(
                "warn",
                "milestone-docs-no-system-root",
                f"{rel}: no system design root linked from milestone; link `services/<repo>/systems/<system>.md` "
                f"and run `ostler milestone check-docs {milestone.name}`",
                path=rel,
                line=1,
                ref=milestone.name,
            )
        )
        return findings

    severity = "error" if milestone.status in ("approved", "authored") else "warn"
    for feat in report.features:
        if not feat.complete:
            findings.append(
                Finding(
                    severity,
                    "milestone-feature-docs-incomplete",
                    f"{feat.path}: missing {', '.join(feat.missing())}",
                    path=feat.path,
                    line=1,
                    ref=milestone.name,
                )
            )
    return findings
