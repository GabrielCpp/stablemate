"""Hold the code tree of one system to its design pages: every placed module exists, nothing sits beside them, and no outsider imports past a page's root."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

from ostler.system_design import contract

_CONTRACT = re.compile(r"^## Contract\s*$", re.MULTILINE)
SOURCE_SUFFIX = ".py"
TEST_FOLDERS = frozenset({"tests", "test"})


@dataclass(frozen=True)
class Placed:
    """One module a page places: the page, and the module's path under a root with no suffix."""

    page: str
    module: str


def _pages(system_page: Path) -> list[Path]:
    folder = system_page.with_suffix("")
    found = [page for page in sorted(folder.rglob("*.md")) if page.name != "index.md" and "manuals" not in page.relative_to(folder).parts]
    return [page for page in found if _CONTRACT.search(page.read_text(encoding="utf-8"))]


def _is_test(path: Path) -> bool:
    return path.name.startswith("test_") or path.name == "conftest.py" or bool(TEST_FOLDERS & set(path.parts))


def _holds_source(folder: Path) -> bool:
    return any(not _is_test(file.relative_to(folder)) for file in folder.rglob(f"*{SOURCE_SUFFIX}"))


def _found(root: Path, module: str) -> Path | None:
    file = root / f"{module}{SOURCE_SUFFIX}"
    package = root / module
    if file.is_file():
        return file
    return package if (package / f"__init__{SOURCE_SUFFIX}").is_file() else None


def _beside(root: Path, level: str, allowed: set[str], other_roots: list[Path]) -> list[str]:
    folder = root / level if level else root
    loose: list[str] = []
    for entry in sorted(folder.iterdir()) if folder.is_dir() else []:
        name = entry.stem if entry.is_file() else entry.name
        inner = f"{level}/{name}" if level else name
        if name.startswith(("__", ".")) or inner in allowed or _is_test(Path(entry.name)):
            continue
        if any(other == entry or entry in other.parents for other in other_roots):
            continue
        if (entry.is_file() and entry.suffix == SOURCE_SUFFIX) or (entry.is_dir() and _holds_source(entry)):
            loose.append(entry.name)
    return loose


def _dotted(folder: Path) -> str:
    parts: list[str] = []
    while (folder / f"__init__{SOURCE_SUFFIX}").is_file():
        parts.append(folder.name)
        folder = folder.parent
    return ".".join(reversed(parts))


def _imported(file: Path, own: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(own.split(".")[: len(own.split(".")) - node.level + 1]) if node.level else ""
            module = ".".join(part for part in (base, node.module or "") if part)
            names |= {module} | {f"{module}.{alias.name}" for alias in node.names}
    return names


def _inside(root: Path, packages: dict[str, Placed]) -> list[str]:
    prefix = _dotted(root)
    if not prefix:
        return []
    modules = {
        ".".join((prefix, *file.relative_to(root).with_suffix("").parts)).removesuffix(".__init__")
        for file in root.rglob(f"*{SOURCE_SUFFIX}")
    }
    findings: list[str] = []
    for file in sorted(root.rglob(f"*{SOURCE_SUFFIX}")):
        rel = file.relative_to(root)
        if _is_test(rel):
            continue
        own = ".".join((prefix, *rel.with_suffix("").parts))
        reached = _imported(file, own) & modules
        for module, placed in packages.items():
            home = f"{prefix}.{module.replace('/', '.')}"
            if own == home or own.startswith(f"{home}."):
                continue
            past = sorted(name.removeprefix(f"{home}.") for name in reached if name.startswith(f"{home}."))
            if past:
                listed = ", ".join(f"`{name}`" for name in past)
                findings.append(f"`{rel.as_posix()}` imports {listed} from inside `{module}`, the package of {placed.page}. An outsider imports its root alone.")
    return findings


def build(system_page: Path, skill_roots: list[Path], repo: Path | None) -> dict:
    """Every place where the code of the system at *system_page* and its pages disagree on what module holds what."""
    findings: list[str] = []
    placed: list[Placed] = []
    roots: list[str] = []
    home = system_page.parent
    for page in _pages(system_page):
        name = page.relative_to(home).as_posix()
        found = contract.build(page, skill_roots, repo)
        findings += [f"`{name}`: {finding}" for finding in found["findings"]]
        code = found.get("code")
        if code:
            roots = code["roots"]
            placed += [Placed(name, path.removesuffix(SOURCE_SUFFIX)) for path in code["paths"]]
    if repo is None or not roots:
        findings.append(f"no folder of `.agent-checks.toml` is mapped to `{system_page.stem}`, so no code is held to its pages")
        return {"system": system_page.stem, "roots": roots, "modules": [], "findings": findings}
    folders = [repo / root for root in roots]
    by_module: dict[str, Placed] = {}
    for one in placed:
        if one.module in by_module:
            findings.append(f"`{one.page}` and `{by_module[one.module].page}` both place `{one.module}`")
        by_module.setdefault(one.module, one)
    homes = {module: next((root for root in folders if _found(root, module)), None) for module in by_module}
    for module, root in homes.items():
        if root is None:
            findings.append(f"`{by_module[module].page}` places `{module}{SOURCE_SUFFIX}`, and no mapped folder holds it")
    levels = {"/".join(module.split("/")[:cut]) for module in by_module for cut in range(len(module.split("/")))}
    allowed = set(by_module) | levels
    for root in folders:
        others = [other for other in folders if other != root]
        for level in sorted(levels):
            for name in _beside(root, level, allowed, others):
                where = "/".join(part for part in (root.relative_to(repo).as_posix(), level, name) if part)
                findings.append(f"`{where}` holds code, and no page places it")
        packages = {module: one for module, one in by_module.items() if (root / module).is_dir()}
        findings += _inside(root, packages)
    return {
        "system": system_page.stem,
        "roots": roots,
        "modules": [{"page": one.page, "module": one.module, "found": homes[one.module] is not None} for one in by_module.values()],
        "findings": list(dict.fromkeys(findings)),
    }
