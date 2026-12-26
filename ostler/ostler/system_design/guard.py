"""Deterministic system-design guardrails: glossary synonyms, scattered discriminators, ceilings, and outcome anchors."""

from __future__ import annotations

import ast
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ostler.system_design.contract import CHECKS_FILE

SOURCE_SUFFIX = ".py"
TEST_FOLDERS = frozenset({"tests", "test"})
_LINK = re.compile(r"\[(?P<label>[^\]]+)\]\((?P<target>[^)\s#]+)[^)]*\)")
_GLOSSARY_BULLET = re.compile(r"^- \*\*(?P<name>[A-Za-z][A-Za-z0-9_]*)\*\*\s*(?:\(owner:\s*`?(?P<owner>[^`)]+)`?\))?")
_GLOSSARY_ROW = re.compile(r"^\|\s*`?(?P<name>[A-Za-z][A-Za-z0-9_]*)`?\s*\|\s*`?(?P<owner>[^|`]+)`?\s*\|")
_CLI_FLAG = re.compile(r"--[a-z][a-z0-9-]+")

SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"work", "task", "job", "todo", "item", "step", "action", "backlog"}),
    frozenset({"list", "queue", "checklist", "set", "tracker", "board", "pile", "buffer", "ledger"}),
    frozenset({"items", "entries", "tasks", "jobs", "todos", "records", "elements"}),
    frozenset({"done", "completed", "finished", "closed", "resolved"}),
    frozenset({"pending", "open", "remaining", "queued", "active"}),
    frozenset({"add", "append", "push", "enqueue", "register"}),
    frozenset({"pop", "next", "dequeue", "take", "pull"}),
    frozenset({"complete", "finish", "mark_done", "close", "resolve"}),
)


@dataclass(frozen=True)
class SourceModule:
    rel: str
    path: Path
    tree: ast.Module


@dataclass(frozen=True)
class GlossaryEntry:
    name: str
    owner: str


@dataclass(frozen=True)
class ClassShape:
    rel: str
    lineno: int
    name: str
    fields: frozenset[str]
    methods: frozenset[str]


def _is_test(path: Path) -> bool:
    return path.name.startswith("test_") or path.name == "conftest.py" or bool(TEST_FOLDERS & set(path.parts))


def _words(identifier: str) -> list[str]:
    step = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", identifier)
    step = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", step)
    return [part for part in re.split(r"[^a-z0-9]+", step.lower()) if part]


def _canonical_token(word: str) -> str:
    for index, group in enumerate(SYNONYM_GROUPS):
        if word in group:
            return f"~g{index}"
    return word


def _canonical_signature(identifier: str) -> tuple[str, ...]:
    return tuple(_canonical_token(word) for word in _words(identifier))


def _load_config(repo: Path | None) -> dict:
    file = repo / CHECKS_FILE if repo else None
    if file is None or not file.is_file():
        return {}
    return tomllib.loads(file.read_text(encoding="utf-8")).get("design-guard", {})


def _load_sources(repo: Path, roots: list[str], findings: list[str]) -> list[SourceModule]:
    sources: list[SourceModule] = []
    seen: set[Path] = set()
    for root_name in roots:
        root = repo / root_name
        if not root.is_dir():
            continue
        for file in sorted(root.rglob(f"*{SOURCE_SUFFIX}")):
            resolved = file.resolve()
            if resolved in seen or _is_test(file.relative_to(root)):
                continue
            seen.add(resolved)
            rel = file.relative_to(repo).as_posix()
            try:
                tree = ast.parse(file.read_text(encoding="utf-8"), filename=rel)
            except SyntaxError as exc:
                findings.append(f"`{rel}`: syntax error at line {exc.lineno}: {exc.msg}")
                continue
            sources.append(SourceModule(rel, file, tree))
    return sources


def _section_lines(text: str, heading: str) -> list[str] | None:
    lines: list[str] = []
    inside = False
    found = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == heading
            if inside:
                found = True
        elif inside:
            lines.append(line)
    return lines if found else None


def _read_glossary(system_page: Path, config: dict) -> list[GlossaryEntry]:
    entries: dict[str, GlossaryEntry] = {}
    index_page = system_page.parent / "index.md"
    if index_page.is_file():
        lines = _section_lines(index_page.read_text(encoding="utf-8"), "## Glossary") or []
        for line in lines:
            stripped = line.strip()
            match = _GLOSSARY_BULLET.match(stripped) or _GLOSSARY_ROW.match(stripped)
            if match:
                name = match["name"].strip()
                if name.lower() in {"concept", "term", "name"}:
                    continue
                owner = (match["owner"] or "").strip()
                entries[name] = GlossaryEntry(name, owner)
    glossary_cfg = config.get("glossary", {})
    if isinstance(glossary_cfg, dict):
        concepts = glossary_cfg.get("concepts", {})
        if isinstance(concepts, dict):
            for name, owner in concepts.items():
                entries[str(name)] = GlossaryEntry(str(name), str(owner))
    return list(entries.values())


def _extract_class_shapes(sources: list[SourceModule]) -> list[ClassShape]:
    shapes: list[ClassShape] = []
    for src in sources:
        for node in ast.walk(src.tree):
            if not isinstance(node, ast.ClassDef):
                continue
            fields: set[str] = set()
            methods: set[str] = set()
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fields.add(item.target.id)
                elif isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            fields.add(target.id)
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("__"):
                        methods.add(item.name)
                    if item.name == "__init__":
                        for stmt in ast.walk(item):
                            if isinstance(stmt, ast.Assign):
                                for target in stmt.targets:
                                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                                        fields.add(target.attr)
                            elif isinstance(stmt, ast.AnnAssign):
                                if isinstance(stmt.target, ast.Attribute) and isinstance(stmt.target.value, ast.Name) and stmt.target.value.id == "self":
                                    fields.add(stmt.target.attr)
            shapes.append(ClassShape(src.rel, node.lineno, node.name, frozenset(fields), frozenset(methods)))
    return shapes


def _owner_matches(rel: str, owner: str) -> bool:
    if not owner:
        return False
    norm_owner = owner.strip().removesuffix(SOURCE_SUFFIX).casefold()
    stem = Path(rel).stem.casefold()
    rel_no_ext = rel.removesuffix(SOURCE_SUFFIX).casefold()
    return stem == norm_owner or rel_no_ext.endswith(f"/{norm_owner}") or rel_no_ext == norm_owner


def _canonical_field_set(names: frozenset[str]) -> frozenset[str]:
    return frozenset(_canonical_token(part) for name in names for part in _words(name) if part)


def _check_glossary(system_page: Path, sources: list[SourceModule], config: dict, findings: list[str]) -> None:
    entries = _read_glossary(system_page, config)
    if not entries:
        return
    shapes = _extract_class_shapes(sources)
    by_name = {shape.name: shape for shape in shapes}
    for entry in entries:
        canonical_sig = _canonical_signature(entry.name)
        canonical_shape = by_name.get(entry.name)
        canonical_attrs = (
            _canonical_field_set(canonical_shape.fields | canonical_shape.methods) if canonical_shape else frozenset()
        )
        for shape in shapes:
            if _owner_matches(shape.rel, entry.owner):
                continue
            if shape.name == entry.name:
                findings.append(
                    f"`{shape.rel}:{shape.lineno}`: defines `{shape.name}` outside Glossary owner `{entry.owner}`"
                )
                continue
            same_synonym_name = len(canonical_sig) >= 2 and _canonical_signature(shape.name) == canonical_sig
            overlap = (
                canonical_attrs & _canonical_field_set(shape.fields | shape.methods)
                if canonical_attrs
                else frozenset()
            )
            semantic_overlap = len([tok for tok in overlap if tok.startswith("~g")]) >= 2
            if same_synonym_name or semantic_overlap:
                reason = "synonym name" if same_synonym_name else "overlapping state/method shape"
                findings.append(
                    f"`{shape.rel}:{shape.lineno}`: `{shape.name}` duplicates Glossary concept `{entry.name}` ({reason}); reuse `{entry.name}` from `{entry.owner}`"
                )


def _branch_string_sets(node: ast.AST) -> list[frozenset[str]]:
    sets: list[frozenset[str]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.If):
            vals = _collect_if_chain_strings(child)
            if len(vals) >= 2:
                sets.append(frozenset(vals))
        elif isinstance(child, ast.Match):
            vals = {
                case.pattern.value.value.casefold()
                for case in child.cases
                if isinstance(case.pattern, ast.MatchValue)
                and isinstance(case.pattern.value, ast.Constant)
                and isinstance(case.pattern.value.value, str)
            }
            if len(vals) >= 2:
                sets.append(frozenset(vals))
    return sets


def _collect_if_chain_strings(node: ast.If) -> set[str]:
    vals: set[str] = set()
    cur: ast.If | None = node
    while cur is not None:
        if isinstance(cur.test, ast.Compare):
            for comp in cur.test.comparators:
                if isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                    vals.add(comp.value.casefold())
        if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
            cur = cur.orelse[0]
        else:
            cur = None
    return vals


def _check_scattered_discriminators(sources: list[SourceModule], findings: list[str]) -> None:
    sites: dict[frozenset[str], list[str]] = {}
    for src in sources:
        for node in ast.walk(src.tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            seen_in_func: set[frozenset[str]] = set()
            for token_set in _branch_string_sets(node):
                if token_set not in seen_in_func:
                    seen_in_func.add(token_set)
                    sites.setdefault(token_set, []).append(f"{src.rel}:{node.lineno} ({node.name})")
    for token_set, locations in sorted(sites.items(), key=lambda item: sorted(item[0])):
        if len(locations) >= 2:
            labels = ", ".join(sorted(token_set))
            findings.append(
                f"scattered variant branching on `{{{labels}}}` across {len(locations)} functions ({', '.join(locations[:3])}); consolidate behind a single Factory or polymorphic interface"
            )


def _check_ceilings_and_flags(
    system_page: Path,
    pages: list[Path],
    sources: list[SourceModule],
    config: dict,
    findings: list[str],
) -> None:
    ceilings_root = config.get("ceilings", {})
    ceilings: dict = {}
    if isinstance(ceilings_root, dict):
        system_specific = ceilings_root.get(system_page.stem)
        ceilings = system_specific if isinstance(system_specific, dict) else ceilings_root
    if isinstance(ceilings.get("parts"), int) and len(pages) > ceilings["parts"]:
        findings.append(
            f"`{system_page.stem}` has {len(pages)} parts, exceeding `[design-guard.ceilings]` parts ceiling of {ceilings['parts']}"
        )
    all_page_text = "\n".join(
        page.read_text(encoding="utf-8") for page in [system_page, *pages] if page.is_file()
    )
    code_flags: dict[str, str] = {}
    for src in sources:
        for node in ast.walk(src.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        for flag in _CLI_FLAG.findall(arg.value):
                            code_flags.setdefault(flag, f"{src.rel}:{node.lineno}")
    for flag, where in sorted(code_flags.items()):
        if flag not in all_page_text:
            findings.append(f"`{where}`: CLI flag `{flag}` is not declared in any `{system_page.stem}` design page")
    if isinstance(ceilings.get("flags"), int) and len(code_flags) > ceilings["flags"]:
        findings.append(
            f"`{system_page.stem}` declares {len(code_flags)} CLI flags, exceeding `[design-guard.ceilings]` flags ceiling of {ceilings['flags']}"
        )
    if isinstance(ceilings.get("interfaces"), int):
        public_defs = sum(
            1
            for src in sources
            for node in src.tree.body
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_")
        )
        if public_defs > ceilings["interfaces"]:
            findings.append(
                f"`{system_page.stem}` exposes {public_defs} public definitions, exceeding `[design-guard.ceilings]` interfaces ceiling of {ceilings['interfaces']}"
            )


def _check_outcomes(system_page: Path, pages: list[Path], config: dict, findings: list[str]) -> None:
    outcomes_cfg = config.get("outcomes", {})
    require_outcomes = isinstance(outcomes_cfg, dict) and bool(outcomes_cfg.get("require", False))
    home = system_page.parent
    for page in [system_page, *pages]:
        if not page.is_file():
            continue
        rel = page.relative_to(home).as_posix()
        lines = _section_lines(page.read_text(encoding="utf-8"), "## Outcomes")
        if lines is None:
            if require_outcomes and page != system_page:
                findings.append(f"`{rel}`: missing `## Outcomes` section anchoring this part to a user outcome")
            continue
        links = [match["target"] for line in lines for match in _LINK.finditer(line)]
        if not links:
            findings.append(f"`{rel}`: `## Outcomes` declares zero user outcome links; remove or anchor this part")
            continue
        for target in links:
            resolved = (page.parent / target).resolve()
            if not resolved.exists():
                findings.append(
                    f"`{rel}`: outcome link `{target}` does not exist; remove or re-anchor this orphan part"
                )


def check_system(
    system_page: Path,
    pages: list[Path],
    repo: Path | None,
    roots: list[str],
) -> list[str]:
    """Run deterministic glossary, scattered-discriminator, ceiling/flag, and outcome-anchor checks."""
    findings: list[str] = []
    config = _load_config(repo)
    _check_outcomes(system_page, pages, config, findings)
    if repo is None or not roots:
        return findings
    sources = _load_sources(repo, roots, findings)
    _check_glossary(system_page, sources, config, findings)
    _check_scattered_discriminators(sources, findings)
    _check_ceilings_and_flags(system_page, pages, sources, config, findings)
    return findings
