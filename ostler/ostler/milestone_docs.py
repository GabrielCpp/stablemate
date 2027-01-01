"""Root-crawling completeness check for milestone and system-design markdown trees."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from ostler import milestone_target
from ostler.finding import Finding
from ostler.model import Graph, Milestone

_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
_MD_LINK_FULL_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_USE_CASE_CODE_RE = re.compile(r"\b((?:[A-Z]+-)?U\d+)\b")
_BARE_UC_LABEL_RE = re.compile(r"^\s*((?:[A-Z]+-)?U\d+)\.?\s*$")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_SLUG_STRIP_RE = re.compile(r"[^a-z0-9\s-]")
_CONTRACT_ITEM_RE = re.compile(r"^### `([A-Za-z][A-Za-z0-9_-]*)([^`]*)`\s*$")
_SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")
_SYSTEM_PARTS_RE = re.compile(r"^##\s+Parts\s*$", re.MULTILINE)
_SYSTEM_IFACES_RE = re.compile(r"^##\s+Interfaces\s*$", re.MULTILINE)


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


def _iter_md_links(page: Path) -> list[tuple[str, Path, int]]:
    """Every relative `.md` link in *page* outside fenced code blocks."""
    found: list[tuple[str, Path, int]] = []
    fenced = False
    for lineno, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        for href in _LINK_RE.findall(line):
            if href.startswith(("#", "http://", "https://", "mailto:", "file://")):
                continue
            target_part = href.split("#", 1)[0].strip()
            if not target_part.endswith(".md"):
                continue
            found.append((href, (page.parent / target_part).resolve(), lineno))
    return found


def _table_row_groups(page: Path) -> list[set[Path]]:
    """Sets of resolved `.md` targets linked together on the same markdown table row."""
    groups: list[set[Path]] = []
    fenced = False
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or not line.lstrip().startswith("|"):
            continue
        targets: set[Path] = set()
        for href in _LINK_RE.findall(line):
            if href.startswith(("#", "http://", "https://", "mailto:", "file://")):
                continue
            target_part = href.split("#", 1)[0].strip()
            if target_part.endswith(".md"):
                targets.add((page.parent / target_part).resolve())
        if len(targets) >= 2:
            groups.append(targets)
    return groups


def _is_manual(path: Path) -> bool:
    return path.suffix == ".md" and path.name != "index.md" and "manuals" in path.parts


def _is_product_page(path: Path) -> bool:
    return path.suffix == ".md" and path.name != "index.md" and "features" in path.parts


def _is_technical_spec(path: Path) -> bool:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:25]:
        stripped = line.strip()
        if stripped == "---":
            return False
        if stripped == "kind: technical":
            return True
    return False


def _is_system_root(path: Path) -> bool:
    if path.suffix != ".md" or path.name == "index.md" or "systems" not in path.parts:
        return False
    idx = len(path.parts) - 1 - path.parts[::-1].index("systems")
    if len(path.parts) - idx != 2:
        return False
    text = path.read_text(encoding="utf-8")
    return bool(_SYSTEM_PARTS_RE.search(text) and _SYSTEM_IFACES_RE.search(text))


def _is_system_concept(path: Path, system_roots: set[Path]) -> bool:
    if path.suffix != ".md" or path.name == "index.md" or "manuals" in path.parts:
        return False
    for root in system_roots:
        folder = root.with_suffix("")
        if path.is_relative_to(folder) and not _is_technical_spec(path):
            return True
    return False


def _shape_and_contract(path: Path) -> tuple[bool, int]:
    """Return `(has_shape, contract_item_count)` for *path*."""
    has_shape = False
    contract_items = 0
    section = ""
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if hit := _SECTION_RE.match(line):
            section = hit.group(1).strip().lower()
            continue
        if section == "shape" and line.strip():
            has_shape = True
        elif section == "contract" and _CONTRACT_ITEM_RE.match(line):
            contract_items += 1
    return has_shape, contract_items


def _rel_display(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _heading_anchors(page: Path) -> set[str]:
    """GitHub-style heading anchors defined in *page*."""
    anchors: set[str] = set()
    fenced = False
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if hit := _HEADING_RE.match(line):
            slug = _SLUG_STRIP_RE.sub("", hit.group(1).strip().lower()).strip()
            slug = re.sub(r"\s+", "-", slug)
            if slug:
                anchors.add(slug)
    return anchors


def check_manual_use_case_links(manual: Path, *, base: Path | None = None) -> list[str]:
    """Refuse bare `U<n>` mentions, uncaptioned `[U<n>](...)` links, or broken anchors in *manual*."""
    resolved = manual.resolve()
    rel = _rel_display(resolved, base or resolved.parent)
    issues: list[str] = []
    lines = resolved.read_text(encoding="utf-8").splitlines()
    in_frontmatter = bool(lines and lines[0].strip() == "---")
    fenced = False
    anchor_cache: dict[Path, set[str]] = {}

    for lineno, line in enumerate(lines, 1):
        if lineno == 1 and in_frontmatter:
            continue
        if in_frontmatter:
            if line.strip() == "---":
                in_frontmatter = False
            continue
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or line.lstrip().startswith("#"):
            continue

        for match in _MD_LINK_FULL_RE.finditer(line):
            label, href = match.group(1), match.group(2)
            if bare := _BARE_UC_LABEL_RE.match(label):
                code = bare.group(1)
                issues.append(
                    f"{rel}:{lineno}: link `[{label}]({href})` must include a descriptive caption telling the reader what `{code}` is"
                )
            if "#" in href and not href.startswith(("http://", "https://", "mailto:", "file://")):
                file_part, anchor = href.split("#", 1)
                target = resolved if not file_part else (resolved.parent / file_part).resolve()
                if target.is_file() and target.suffix == ".md":
                    anchors = anchor_cache.setdefault(target, _heading_anchors(target))
                    if anchor.lower() not in anchors:
                        issues.append(f"{rel}:{lineno}: link anchor `{href}` matches no heading in `{target.name}`")

        plain = _INLINE_CODE_RE.sub(" ", _MD_LINK_FULL_RE.sub(" ", line))
        for code in dict.fromkeys(_USE_CASE_CODE_RE.findall(plain)):
            issues.append(
                f"{rel}:{lineno}: bare use-case reference `{code}` must be a Markdown link with a descriptive caption "
                f"(e.g. `[{code}. <caption text>](<manual>.md#<anchor>)`)"
            )
    return issues


def _crawl(root: Path) -> tuple[set[Path], dict[Path, set[Path]], dict[Path, set[Path]], list[set[Path]], list[str]]:
    visited: set[Path] = set()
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
        row_groups.extend(_table_row_groups(current))
        for href, target, lineno in _iter_md_links(current):
            if not target.is_file():
                errors.append(f"{current.name}:{lineno}: broken markdown link `{href}`")
                continue
            outgoing.setdefault(current, set()).add(target)
            incoming.setdefault(target, set()).add(current)
            if target not in visited:
                queue.append(target)
    return visited, outgoing, incoming, row_groups, errors


def _neighbors(page: Path, outgoing: dict[Path, set[Path]], incoming: dict[Path, set[Path]], rows: list[set[Path]]) -> set[Path]:
    linked = set(outgoing.get(page, set())) | set(incoming.get(page, set()))
    for row in rows:
        if page in row:
            linked |= row
    expanded = set(linked)
    for peer in linked:
        if _is_product_page(peer) or _is_manual(peer):
            expanded |= outgoing.get(peer, set())
            expanded |= incoming.get(peer, set())
    expanded.discard(page)
    return expanded


def check_docs_from_root(
    root: Path,
    *,
    base: Path | None = None,
    milestone_folder: Path | None = None,
    milestone_name: str = "",
) -> DocsCheckReport:
    """Crawl from *root* following markdown links and verify every feature's documentation triangle."""
    resolved_root = root.resolve()
    display_base = (base or resolved_root.parent).resolve()
    if not resolved_root.is_file():
        return DocsCheckReport(
            root=_rel_display(resolved_root, display_base),
            milestone=milestone_name,
            has_system_root=False,
            crawled_pages=0,
            features=(),
            errors=(f"root markdown not found: {resolved_root}",),
        )

    visited, outgoing, incoming, rows, errors = _crawl(resolved_root)
    for page in sorted(visited):
        if _is_manual(page):
            errors.extend(check_manual_use_case_links(page, base=display_base))
    system_roots = {p for p in visited if _is_system_root(p)}
    if _is_system_root(resolved_root):
        system_roots.add(resolved_root)

    if milestone_folder is not None and milestone_target.has_target(milestone_folder):
        expected_target = (
            *milestone_target.target_manuals(milestone_folder),
            *milestone_target.target_features(milestone_folder),
            *milestone_target.target_systems(milestone_folder),
        )
        for target_file in expected_target:
            if target_file.resolve() not in visited:
                errors.append(
                    f"{_rel_display(target_file, display_base)}: unreachable by following links from "
                    f"`{_rel_display(resolved_root, display_base)}`"
                )

    feature_statuses: list[FeatureDocStatus] = []
    if system_roots:
        concept_pages: list[Path] = []
        for sys_root in sorted(system_roots):
            folder = sys_root.with_suffix("")
            if folder.is_dir():
                for candidate in sorted(folder.rglob("*.md")):
                    if _is_system_concept(candidate.resolve(), system_roots):
                        concept_pages.append(candidate.resolve())
        for concept in concept_pages:
            reachable = concept in visited
            peers = _neighbors(concept, outgoing, incoming, rows) if reachable else set()
            manuals = tuple(sorted(_rel_display(p, display_base) for p in peers if _is_manual(p)))
            products = tuple(sorted(_rel_display(p, display_base) for p in peers if _is_product_page(p)))
            has_shape, contract_items = _shape_and_contract(concept)
            status = FeatureDocStatus(
                name=concept.stem,
                path=_rel_display(concept, display_base),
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
            manuals = tuple(sorted(_rel_display(p, display_base) for p in peers if _is_manual(p)))
            has_shape, contract_items = _shape_and_contract(resolved)
            status = FeatureDocStatus(
                name=resolved.stem,
                path=_rel_display(resolved, display_base),
                reachable=reachable,
                manuals=manuals,
                product_pages=(_rel_display(resolved, display_base),),
                has_shape=has_shape,
                contract_items=contract_items,
            )
            feature_statuses.append(status)
            if not status.complete:
                errors.append(f"{status.path}: missing {', '.join(status.missing())}")
    else:
        errors.append(f"{_rel_display(resolved_root, display_base)}: no system design root or target features reached")

    return DocsCheckReport(
        root=_rel_display(resolved_root, display_base),
        milestone=milestone_name,
        has_system_root=bool(system_roots),
        crawled_pages=len(visited),
        features=tuple(feature_statuses),
        errors=tuple(errors),
    )


def check_milestone_docs(graph: Graph, name: str, *, root_override: Path | None = None) -> DocsCheckReport:
    """Crawl a milestone (or explicit system-design root) and check feature documentation completeness."""
    if root_override is not None:
        return check_docs_from_root(root_override, base=graph.root, milestone_name=name)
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
    )


def doctor_findings(graph: Graph, milestone: Milestone) -> list[Finding]:
    """Emit `ostler doctor` findings for root-crawled documentation completeness of *milestone*."""
    report = check_docs_from_root(
        milestone.path,
        base=graph.root,
        milestone_folder=milestone.path.parent,
        milestone_name=milestone.name,
    )
    findings: list[Finding] = []
    if not report.has_system_root:
        rel = _rel_display(milestone.path, graph.root)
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
