"""Milestone material registry (`materials:` in `milestone.md`), story claims, and unit extraction."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from ostler import markdown, milestone_target
from ostler._vendor.stablemate_core import books
from ostler.model import Graph, Milestone

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_REGISTERED_HEADING = "## Registered Material"
_DATA_DELIVERS_RE = re.compile(r'data-delivers\s*=\s*"([^"]+)"')
_CONTRACT_ITEM_RE = re.compile(r"^### `([A-Za-z][A-Za-z0-9_-]*)([^`]*)`\s*$")
_DELIVERS_MANUAL_RE = re.compile(
    r"^(manuals/[^#\s]+)#((?:[A-Z]+-)?U\d+)(?:\s+steps?\s+(\d+)(?:-(\d+))?)?$"
)


@dataclass(frozen=True)
class RegistryResult:
    """Result of updating milestone materials, milestone notes, or story claims."""

    ok: bool
    message: str
    paths: tuple[Path, ...] = ()
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "message": self.message,
            "paths": [str(p) for p in self.paths],
            "errors": list(self.errors),
        }


def dump_markdown(frontmatter: dict[str, object], body: str) -> str:
    """Serialize YAML frontmatter and markdown body consistently."""
    clean_body = body.lstrip("\n").rstrip() + "\n"
    if not frontmatter:
        return clean_body
    rendered = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{rendered}\n---\n\n{clean_body}"


def systems_dir(graph: Graph) -> Path | None:
    if graph.code is not None:
        return books.systems_home(graph.code).resolve()
    return None


def _normalize_ref(ref: str, *, product_root: Path, systems_root: Path | None) -> str:
    clean = ref.strip().replace("\\", "/")
    if clean.startswith(("manuals/", "mockups/", "features/", "systems/")):
        return clean
    candidate = Path(clean)
    if candidate.is_absolute():
        resolved = candidate.resolve()
        if resolved.is_relative_to(product_root):
            return resolved.relative_to(product_root).as_posix()
        if systems_root is not None and resolved.is_relative_to(systems_root):
            return "systems/" + resolved.relative_to(systems_root).as_posix()
    return clean


def resolve_material_path(ref: str, *, product_root: Path, systems_root: Path | None) -> Path | None:
    base_ref = ref.split("#", 1)[0]
    if base_ref.startswith(("manuals/", "mockups/", "features/")):
        return (product_root / base_ref).resolve()
    if base_ref.startswith("systems/") and systems_root is not None:
        return (systems_root / base_ref.removeprefix("systems/")).resolve()
    return None


def _rel_link(from_dir: Path, target: Path) -> str:
    return Path(os.path.relpath(target.resolve(), from_dir.resolve())).as_posix()


def registered_materials(milestone: Milestone) -> list[str]:
    """Read normalized `materials:` entries declared in *milestone*'s frontmatter."""
    raw = (markdown.split(milestone.path.read_text(encoding="utf-8")).frontmatter or {}).get("materials")
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    return []


def register_milestone_materials(
    graph: Graph,
    milestone_name: str,
    refs: list[str],
    *,
    remove: bool = False,
) -> RegistryResult:
    """Add or remove canonical material references in `<milestone>/milestone.md`."""
    milestone = graph.milestone_by_name(milestone_name)
    if milestone is None:
        return RegistryResult(False, f"no milestone `{milestone_name}` found", errors=(f"unknown milestone `{milestone_name}`",))
    product_root = milestone.path.parent.parent.parent.resolve()
    systems_root = systems_dir(graph)

    doc = markdown.split(milestone.path.read_text(encoding="utf-8"))
    fm = dict(doc.frontmatter or {})
    existing = [str(item).strip() for item in (fm.get("materials") or []) if str(item).strip()]
    updated = list(existing)

    for raw_ref in refs:
        norm = _normalize_ref(raw_ref, product_root=product_root, systems_root=systems_root)
        if remove:
            updated = [item for item in updated if item != norm]
            continue
        target = resolve_material_path(norm, product_root=product_root, systems_root=systems_root)
        if target is None or not target.is_file():
            return RegistryResult(
                False,
                f"material `{norm}` does not exist on disk",
                errors=(f"cannot register missing material `{norm}`",),
            )
        if norm not in updated:
            updated.append(norm)

    fm["materials"] = updated
    body = _sync_registered_section(doc.body, updated, milestone.path.parent, product_root, systems_root)
    milestone.path.write_text(dump_markdown(fm, body), encoding="utf-8")
    verb = "unregistered" if remove else "registered"
    return RegistryResult(True, f"{verb} {len(refs)} material(s) on {milestone.name}", (milestone.path,))


def _sync_registered_section(
    body: str,
    materials: list[str],
    milestone_dir: Path,
    product_root: Path,
    systems_root: Path | None,
) -> str:
    lines_out = [_REGISTERED_HEADING, ""]
    if not materials:
        lines_out.append("None registered yet.")
    else:
        for ref in materials:
            target = resolve_material_path(ref, product_root=product_root, systems_root=systems_root)
            if target is not None:
                lines_out.append(f"- [{ref}]({_rel_link(milestone_dir, target)})")
            else:
                lines_out.append(f"- `{ref}`")
    block = "\n".join(lines_out)

    pattern = re.compile(r"^## Registered Material\b.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
    if pattern.search(body):
        return pattern.sub(block + "\n\n", body, count=1).rstrip() + "\n"
    pointers = re.compile(r"^## Pointers\b", re.MULTILINE)
    if pointers.search(body):
        return pointers.sub(block + "\n\n## Pointers", body, count=1).rstrip() + "\n"
    return body.rstrip() + "\n\n" + block + "\n"


def write_milestone_note(
    graph: Graph,
    milestone_name: str,
    kind: str,
    topic: str,
    *,
    body: str,
    title: str = "",
) -> RegistryResult:
    """Write a `grills/<topic>.md` or `decisions/<topic>.md` record inside a milestone folder."""
    if kind not in ("grills", "decisions") or not _SLUG_RE.match(topic):
        return RegistryResult(False, f"invalid milestone record kind `{kind}` or topic `{topic}`")
    milestone = graph.milestone_by_name(milestone_name)
    if milestone is None:
        return RegistryResult(False, f"no milestone `{milestone_name}` found")
    target = milestone.path.parent / kind / f"{topic}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    fm = {"type": kind[:-1], "milestone": milestone.name, "title": title or topic.replace("-", " ").title()}
    target.write_text(dump_markdown(fm, body), encoding="utf-8")
    return RegistryResult(True, f"wrote {milestone.name}/{kind}/{topic}.md", (target,))


def update_story_doc(
    graph: Graph,
    story_ref: str,
    *,
    body: str | None = None,
    title: str = "",
    delivers: list[str] | None = None,
    services: list[str] | None = None,
    lines: list[str] | None = None,
) -> RegistryResult:
    """Update a story's frontmatter (`delivers`, `services`, `lines`, `title`) and/or stdin body."""
    found = next((s for e in graph.epics for s in e.stories if story_ref in {s.eid, s.slug}), None)
    if found is None or found.story_md is None:
        return RegistryResult(False, f"no story `{story_ref}` found")
    split = markdown.split(found.story_md.read_text(encoding="utf-8"))
    fm = dict(split.frontmatter or {})
    if title:
        fm["title"] = title
    if delivers is not None:
        fm["delivers"] = list(delivers)
    if services is not None:
        fm["services"] = list(services)
    if lines is not None:
        fm["lines"] = list(lines)
    final_body = split.body if body is None else body
    found.story_md.write_text(dump_markdown(fm, final_body), encoding="utf-8")
    return RegistryResult(True, f"updated story {found.eid}", (found.story_md,))


def _contract_items(path: Path) -> list[str]:
    items: list[str] = []
    in_contract = False
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith("## "):
            in_contract = line[3:].strip().lower() == "contract"
            continue
        if in_contract and (hit := _CONTRACT_ITEM_RE.match(line)):
            items.append(hit.group(1))
    return items


def extract_registered_units(graph: Graph, milestone: Milestone) -> milestone_target.TargetUnits:
    """Extract every deliverable unit from `materials:` registered in *milestone*."""
    product_root = milestone.path.parent.parent.parent.resolve()
    sys_root = systems_dir(graph)
    manual_steps: set[str] = set()
    manual_removals: set[str] = set()
    feature_sections: set[str] = set()
    system_sections: set[str] = set()
    mockup_units: set[str] = set()

    for ref in registered_materials(milestone):
        path = resolve_material_path(ref, product_root=product_root, systems_root=sys_root)
        if path is None or not path.is_file():
            continue
        stem = ref.removesuffix(".md").removesuffix(".html")
        if ref.startswith("manuals/") and path.suffix == ".md":
            cases, removed = milestone_target.active_cases_text(path.read_text(encoding="utf-8"), path.name)
            for code in removed:
                manual_removals.add(f"{stem}#{code}")
            for uc in cases:
                if uc.code in removed:
                    continue
                count = sum(1 for s in uc.steps if not s.startswith("Result:"))
                for idx in range(1, count + 1):
                    manual_steps.add(f"{stem}#{uc.code} step {idx}")
        elif ref.startswith("features/") and path.suffix == ".md":
            active, removed = milestone_target.feature_sections_from_text(path.read_text(encoding="utf-8"))
            for slug in (*active, *removed):
                feature_sections.add(f"{stem}#{slug}")
        elif ref.startswith("systems/") and path.suffix == ".md":
            contracts = _contract_items(path)
            if contracts:
                for item in contracts:
                    system_sections.add(f"{stem}#{item}")
            else:
                active, removed = milestone_target.feature_sections_from_text(path.read_text(encoding="utf-8"))
                for slug in (*active, *removed):
                    if slug not in {
                        "never-knows",
                        "lexicon",
                        "outside",
                        "parts",
                        "interfaces",
                        "how-it-works",
                        "use-cases",
                        "shape",
                        "invariants",
                    }:
                        system_sections.add(f"{stem}#{slug}")
        elif ref.startswith("mockups/") and path.suffix == ".html":
            text = path.read_text(encoding="utf-8")
            for hit in _DATA_DELIVERS_RE.finditer(text):
                if unit := hit.group(1).strip():
                    mockup_units.add(f"{stem}#{unit}")
            if "data-delivers-layout" in text:
                mockup_units.add(f"{stem}#layout")

    return milestone_target.TargetUnits(
        manual_steps=frozenset(manual_steps),
        manual_removals=frozenset(manual_removals),
        feature_sections=frozenset(feature_sections),
        mockup_units=frozenset(mockup_units),
        system_sections=frozenset(system_sections),
    )


def _strip_ext(prefix: str) -> str:
    return prefix.removesuffix(".md").removesuffix(".html")


def expand_registered_entry(
    entry: str, units: milestone_target.TargetUnits
) -> tuple[set[str], set[str], set[str], set[str], set[str], list[str]]:
    """Expand one canonical `manuals/|features/|systems/|mockups/` delivers claim into concrete units."""
    ms, mr, fs, mk, ss = set[str](), set[str](), set[str](), set[str](), set[str]()
    errs: list[str] = []
    if hit := _DELIVERS_MANUAL_RE.match(entry):
        prefix, code, first_s, last_s = _strip_ext(hit.group(1)), hit.group(2), hit.group(3), hit.group(4)
        base = f"{prefix}#{code}"
        if first_s is None:
            if base in units.manual_removals:
                mr.add(base)
            else:
                matched = {u for u in units.manual_steps if u.startswith(f"{base} step ")}
                if matched:
                    ms |= matched
                else:
                    errs.append(f"unknown registered manual unit `{entry}`")
        else:
            first, last = int(first_s), int(last_s or first_s)
            if first < 1 or first > last:
                errs.append(f"invalid manual step range `{entry}`")
            else:
                for idx in range(first, last + 1):
                    key = f"{base} step {idx}"
                    if key not in units.manual_steps:
                        errs.append(f"unknown registered manual step `{key}` (from `{entry}`)")
                    else:
                        ms.add(key)
    elif entry.startswith("features/"):
        norm = f"{_strip_ext(entry.split('#', 1)[0])}#{entry.split('#', 1)[1]}" if "#" in entry else _strip_ext(entry)
        if "#" not in entry:
            matched = {u for u in units.feature_sections if u.startswith(f"{norm}#")}
            if matched:
                fs |= matched
            else:
                errs.append(f"unknown registered feature page `{entry}`")
        elif norm in units.feature_sections:
            fs.add(norm)
        else:
            errs.append(f"unknown registered feature section `{entry}`")
    elif entry.startswith("systems/"):
        norm = f"{_strip_ext(entry.split('#', 1)[0])}#{entry.split('#', 1)[1]}" if "#" in entry else _strip_ext(entry)
        if "#" not in entry:
            matched = {u for u in units.system_sections if u.startswith(f"{norm}#")}
            if matched:
                ss |= matched
            else:
                errs.append(f"unknown registered system page `{entry}`")
        elif norm in units.system_sections:
            ss.add(norm)
        else:
            errs.append(f"unknown registered system item `{entry}`")
    elif entry.startswith("mockups/"):
        norm = f"{_strip_ext(entry.split('#', 1)[0])}#{entry.split('#', 1)[1]}" if "#" in entry else _strip_ext(entry)
        if "#" not in entry:
            matched = {u for u in units.mockup_units if u.startswith(f"{norm}#")}
            if matched:
                mk |= matched
            else:
                errs.append(f"unknown registered mockup `{entry}`")
        elif norm in units.mockup_units:
            mk.add(norm)
        else:
            errs.append(f"unknown registered mockup unit `{entry}`")
    else:
        errs.append(f"unrecognized registered delivery `{entry}`")
    return ms, mr, fs, mk, ss, errs


REGISTERED_PREFIXES = ("manuals/", "features/", "systems/", "mockups/")


def check_registered_delivery(
    graph: Graph,
    entry: str,
    milestones: list[Milestone],
    units_cache: dict[Path, milestone_target.TargetUnits],
) -> tuple[Path | None, set[str], str]:
    """Validate *entry* against *milestones*' registered materials; return `(folder, manual_steps, err)`."""
    first_err = ""
    for m in milestones:
        if not registered_materials(m):
            continue
        folder = m.path.parent
        units = units_cache.get(folder)
        if units is None:
            units = extract_registered_units(graph, m)
            units_cache[folder] = units
        ms, _, _, _, _, errs = expand_registered_entry(entry, units)
        if not errs:
            return folder, ms, ""
        first_err = first_err or errs[0]
    return None, set(), first_err or f"`{entry}` matches no registered milestone material"
