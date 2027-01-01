"""Target-only milestone layout (`M/target/`): scaffolding, target unit extraction, journeys, and readiness checks."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ostler import markdown, milestone_areas
from ostler._vendor.stablemate_core import books
from ostler.finding import Finding
from ostler.model import Graph, Milestone, read_doc
from ostler.servicebook.loading import BookError
from ostler.servicebook.scenarios import UseCase, case_named, read_manual_text

TARGET_DIR = "target"
MANUALS_SUBDIR = "manuals"
FEATURES_SUBDIR = "features"
MOCKUPS_SUBDIR = "mockups"
SYSTEMS_SUBDIR = "systems"

_DELIVERS_MANUAL = re.compile(
    r"^(target/manuals/[^#\s]+)#((?:[A-Z]+-)?U\d+)(?:\s+steps?\s+(\d+)(?:-(\d+))?)?$"
)
_REMOVE_UC = re.compile(r"^#{2,6}\s+((?:[A-Z]+-)?U\d+)\.(?:\s+.*?)?\s*\[REMOVE\]\s*$", re.IGNORECASE)
_REMOVE_TAG = re.compile(r"\s*\[REMOVE\]\s*$", re.IGNORECASE)
_DATA_DELIVERS = re.compile(r'data-delivers\s*=\s*"([^"]+)"')
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class TargetUnits:
    """Every deliverable unit declared inside a milestone's `target/` directory."""

    manual_steps: frozenset[str] = frozenset()
    manual_removals: frozenset[str] = frozenset()
    feature_sections: frozenset[str] = frozenset()
    mockup_units: frozenset[str] = frozenset()
    system_sections: frozenset[str] = frozenset()


def _slugify(text: str) -> str:
    return _NON_ALNUM.sub("-", text.strip().lower()).strip("-")


def _list_field(frontmatter: Mapping[str, object] | None, key: str) -> tuple[str, ...]:
    raw = (frontmatter or {}).get(key)
    if isinstance(raw, list):
        return tuple(str(item).strip() for item in raw if str(item).strip())
    if isinstance(raw, str):
        return tuple(part.strip() for part in raw.split(",") if part.strip())
    return ()


def has_target(folder: Path) -> bool:
    """Whether *folder* uses the target-only milestone layout (`<milestone>/target/`)."""
    return (folder / TARGET_DIR).is_dir()


def target_manuals(folder: Path) -> list[Path]:
    """Every target manual markdown file under `<milestone>/target/manuals/`."""
    base = folder / TARGET_DIR / MANUALS_SUBDIR
    return sorted(p for p in base.glob("*.md") if p.is_file() and p.name != "index.md") if base.is_dir() else []


def target_features(folder: Path) -> list[Path]:
    """Every target feature rule page under `<milestone>/target/features/`."""
    base = folder / TARGET_DIR / FEATURES_SUBDIR
    return sorted(p for p in base.rglob("*.md") if p.is_file() and p.name != "index.md") if base.is_dir() else []


def target_mockups(folder: Path) -> list[Path]:
    """Every target HTML mockup under `<milestone>/target/mockups/`."""
    base = folder / TARGET_DIR / MOCKUPS_SUBDIR
    return sorted(p for p in base.glob("*.html") if p.is_file()) if base.is_dir() else []


def target_systems(folder: Path) -> list[Path]:
    """Every target system architecture page under `<milestone>/target/systems/`."""
    base = folder / TARGET_DIR / SYSTEMS_SUBDIR
    return sorted(p for p in base.rglob("*.md") if p.is_file() and p.name != "index.md") if base.is_dir() else []


def scaffold_target(folder: Path, graph: Graph) -> list[Path]:
    """Create `<milestone>/target/{manuals,features,mockups,systems}/` and sync `services/<repo>/product.yml`."""
    created: list[Path] = []
    for sub in (MANUALS_SUBDIR, FEATURES_SUBDIR, MOCKUPS_SUBDIR, SYSTEMS_SUBDIR):
        (folder / TARGET_DIR / sub).mkdir(parents=True, exist_ok=True)
    if graph.code is not None:
        binding = books.sync_repo_product(graph.code)
        if binding is not None:
            created.append(binding)
    return created


def _services_of(page: Path) -> tuple[str, ...]:
    return _list_field(read_doc(page).frontmatter, "services")


def manual_removed_codes(text: str, frontmatter: Mapping[str, object] | None = None) -> set[str]:
    """Every use case code marked `[REMOVE]` in headings or frontmatter `removes:` of *text*."""
    removed = set(_list_field(frontmatter, "removes"))
    for line in text.splitlines():
        if hit := _REMOVE_UC.match(line):
            removed.add(hit.group(1))
    return removed


def _strip_removed_sections(text: str, removed_codes: set[str]) -> tuple[str, bool]:
    """Drop removed use case sections (up to the next heading); returns `(stripped, had_removal)`."""
    kept: list[str] = []
    skipping = False
    had_removal = bool(removed_codes)
    for line in text.splitlines():
        if _REMOVE_UC.match(line):
            skipping = True
            had_removal = True
            continue
        if (opened := case_named(line)) and opened[0] in removed_codes:
            skipping = True
            had_removal = True
            continue
        if skipping and line.startswith("#"):
            skipping = False
        if not skipping:
            kept.append(line)
    return "\n".join(kept), had_removal


def active_cases_text(text: str, page: str) -> tuple[tuple[UseCase, ...], set[str]]:
    """Parse active use cases and removed codes from a manual's raw markdown *text*."""
    doc = markdown.split(text)
    removed = manual_removed_codes(doc.body, doc.frontmatter)
    stripped, had_removal = _strip_removed_sections(doc.body, removed)
    has_case_line = any(case_named(line) is not None for line in stripped.splitlines())
    if had_removal and not has_case_line:
        return (), removed
    return read_manual_text(stripped, page), removed


def _active_cases(manual: Path) -> tuple[UseCase, ...]:
    cases, _ = active_cases_text(manual.read_text(encoding="utf-8"), manual.name)
    return cases


def feature_sections_from_text(text: str) -> tuple[dict[str, str], set[str]]:
    """Parse a feature page into `(active_slug -> body_text, removed_slugs)` ignoring fenced code blocks."""
    doc = markdown.split(text)
    active: dict[str, str] = {}
    removed: set[str] = set()
    for rem in _list_field(doc.frontmatter, "removes"):
        if slug := _slugify(rem):
            removed.add(slug)
    for section in doc.walk_sections():
        if section.level != 2:
            continue
        heading = section.title.strip()
        lower = heading.lower()
        if lower.startswith("production readiness") or lower == "pointers":
            continue
        is_removed = _REMOVE_TAG.search(heading) is not None
        clean = _REMOVE_TAG.sub("", heading).strip()
        slug = _slugify(clean)
        if not slug:
            continue
        if is_removed or slug in removed:
            removed.add(slug)
            active.pop(slug, None)
        else:
            active[slug] = section.text
    return active, removed


def target_journeys(folder: Path) -> list[milestone_areas.Journey]:
    """Every active use case in `<milestone>/target/manuals/*.md` as a `Journey` record."""
    found: list[milestone_areas.Journey] = []
    for manual in target_manuals(folder):
        services = _services_of(manual)
        try:
            cases = _active_cases(manual)
        except BookError:
            continue
        for case in cases:
            found.append(
                milestone_areas.Journey(
                    slug=f"{manual.stem}-{case.code.lower()}",
                    title=f"{case.code}. {case.wants}",
                    text=" ".join(case.steps),
                    services=services,
                    path=manual,
                    line=1,
                )
            )
    return found


def extract_target_units(folder: Path) -> TargetUnits:
    """Collect every manual step, deletion marker, feature section, and mockup `data-delivers` unit."""
    manual_steps: set[str] = set()
    manual_removals: set[str] = set()
    feature_sections: set[str] = set()
    system_sections: set[str] = set()
    mockup_units: set[str] = set()
    target_root = folder / TARGET_DIR

    for md in target_manuals(folder):
        stem = f"{TARGET_DIR}/{MANUALS_SUBDIR}/{md.stem}"
        cases, removed_codes = active_cases_text(md.read_text(encoding="utf-8"), md.name)
        for code in removed_codes:
            manual_removals.add(f"{stem}#{code}")
        for uc in cases:
            if uc.code in removed_codes:
                continue
            count = sum(1 for s in uc.steps if not s.startswith("Result:"))
            for idx in range(1, count + 1):
                manual_steps.add(f"{stem}#{uc.code} step {idx}")

    for pages, bucket in ((target_features(folder), feature_sections), (target_systems(folder), system_sections)):
        for md in pages:
            rel = md.relative_to(target_root).with_suffix("").as_posix()
            active, removed = feature_sections_from_text(md.read_text(encoding="utf-8"))
            for slug in (*active, *removed):
                bucket.add(f"{TARGET_DIR}/{rel}#{slug}")

    for html in target_mockups(folder):
        stem = f"{TARGET_DIR}/{MOCKUPS_SUBDIR}/{html.stem}"
        text = html.read_text(encoding="utf-8")
        for hit in _DATA_DELIVERS.finditer(text):
            if unit := hit.group(1).strip():
                mockup_units.add(f"{stem}#{unit}")
        if "data-delivers-layout" in text:
            mockup_units.add(f"{stem}#layout")

    return TargetUnits(
        manual_steps=frozenset(manual_steps),
        manual_removals=frozenset(manual_removals),
        feature_sections=frozenset(feature_sections),
        mockup_units=frozenset(mockup_units),
        system_sections=frozenset(system_sections),
    )


def expand_target_entry(
    entry: str, units: TargetUnits
) -> tuple[set[str], set[str], set[str], set[str], set[str], list[str]]:
    """Expand one `target/...` delivers entry into concrete units or an error."""
    ms, mr, fs, mk, ss = set[str](), set[str](), set[str](), set[str](), set[str]()
    errs: list[str] = []
    if hit := _DELIVERS_MANUAL.match(entry):
        prefix, code, first_s, last_s = hit.group(1), hit.group(2), hit.group(3), hit.group(4)
        base = f"{prefix}#{code}"
        if first_s is None:
            if base in units.manual_removals:
                mr.add(base)
            else:
                matched = {u for u in units.manual_steps if u.startswith(f"{base} step ")}
                if matched:
                    ms |= matched
                else:
                    errs.append(f"unknown target manual unit `{entry}`")
        else:
            first, last = int(first_s), int(last_s or first_s)
            if first < 1 or first > last:
                errs.append(f"invalid target manual step range `{entry}`")
            else:
                for idx in range(first, last + 1):
                    key = f"{base} step {idx}"
                    if key not in units.manual_steps:
                        errs.append(f"unknown target manual step `{key}` (from `{entry}`)")
                    else:
                        ms.add(key)
    elif entry.startswith(f"{TARGET_DIR}/{FEATURES_SUBDIR}/"):
        if entry in units.feature_sections:
            fs.add(entry)
        else:
            errs.append(f"unknown target feature section `{entry}`")
    elif entry.startswith(f"{TARGET_DIR}/{SYSTEMS_SUBDIR}/"):
        if entry in units.system_sections:
            ss.add(entry)
        else:
            errs.append(f"unknown target system section `{entry}`")
    elif entry.startswith(f"{TARGET_DIR}/{MOCKUPS_SUBDIR}/"):
        if entry in units.mockup_units:
            mk.add(entry)
        else:
            errs.append(f"unknown target mockup unit `{entry}`")
    else:
        errs.append(f"unrecognized target delivery `{entry}`")
    return ms, mr, fs, mk, ss, errs


def expand_target_pattern(entry: str, units: TargetUnits) -> tuple[set[str], set[str]]:
    """Expand *entry* into atomic unit identifiers even if steps were removed from *units*.

    Returns `(expanded_units, whole_use_case_bases)` so impact checks match deleted steps too.
    """
    cleaned = entry.strip()
    if hit := _DELIVERS_MANUAL.match(cleaned):
        prefix, code, first_s, last_s = hit.group(1), hit.group(2), hit.group(3), hit.group(4)
        base = f"{prefix}#{code}"
        if first_s is not None:
            first, last = int(first_s), int(last_s or first_s)
            if 1 <= first <= last:
                return {f"{base} step {idx}" for idx in range(first, last + 1)}, set()
            return {cleaned}, set()
        if base in units.manual_removals:
            return {base}, {base}
        matched = {u for u in units.manual_steps if u.startswith(f"{base} step ")}
        return (matched, {base}) if matched else ({base}, {base})
    return ({cleaned} if cleaned else set()), set()


def validate_target_entry(folder: Path, entry: str) -> str | None:
    """Return an error string if *entry* (`target/...`) does not match a unit in *folder*, else None."""
    try:
        units = extract_target_units(folder)
    except BookError as exc:
        return str(exc)
    _, _, _, _, _, errs = expand_target_entry(entry, units)
    return errs[0] if errs else None


def validate_target_milestone(graph: Graph, milestone: Milestone, known_books: set[str]) -> list[Finding]:
    """Readiness checks for a target-only milestone's `target/` directory."""
    folder = milestone.path.parent
    findings: list[Finding] = []
    manuals = target_manuals(folder)
    features = target_features(folder)
    systems = target_systems(folder)
    if not manuals and not features and not systems:
        rel = _rel(graph, milestone.path)
        findings.append(
            Finding("error", "milestone-target-empty", f"{rel}: `target/` holds no manual, feature, or system page", path=rel, line=1, ref=milestone.name)
        )
        return findings

    for page in (*manuals, *features, *systems):
        rel = _rel(graph, page)
        if read_doc(page).find_section("Open Decisions") is not None:
            findings.append(
                Finding("error", "milestone-open-decisions", f"{rel}: `## Open Decisions` exists, settle it before approval", path=rel, line=1, ref=milestone.name)
            )
        for href, target_path, line in milestone_areas.links(page):
            if not target_path.exists():
                findings.append(
                    Finding("error", "milestone-dangling-link", f"{rel}: the link `{href}` resolves to no file", path=rel, line=line, ref=href)
                )

    for manual in manuals:
        rel = _rel(graph, manual)
        try:
            _active_cases(manual)
        except BookError as exc:
            findings.append(Finding("error", "milestone-manual-invalid", f"{rel}: {exc}", path=rel, line=1, ref=manual.stem))
        services = _services_of(manual)
        if not services:
            findings.append(
                Finding(
                    "error",
                    "milestone-journey-services",
                    f"{rel}: target manual `{manual.name}` has no `services: [<book>]` frontmatter",
                    path=rel,
                    line=1,
                    ref=manual.stem,
                    suggestion="services: [<book>]",
                )
            )
        for book in services:
            if known_books and book not in known_books:
                findings.append(
                    Finding(
                        "error",
                        "milestone-journey-services",
                        f"{rel}: target manual `{manual.name}` names book `{book}`, which does not exist under services/",
                        path=rel,
                        line=1,
                        ref=manual.stem,
                    )
                )
    from ostler import milestone_docs

    for manual in manuals:
        rel = _rel(graph, manual)
        for issue in milestone_docs.check_manual_use_case_links(manual, base=graph.root):
            findings.append(
                Finding("error", "milestone-manual-bare-use-case", issue, path=rel, line=1, ref=manual.stem)
            )
    findings.extend(milestone_docs.doctor_findings(graph, milestone))
    return findings


def _rel(graph: Graph, path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(graph.root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()
