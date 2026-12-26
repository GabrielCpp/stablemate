"""Hold the code tree of one system to its design pages: every placed module exists, and nothing sits beside them."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ostler.system_design import contract, guard

_CONTRACT = re.compile(r"^## Contract\s*$", re.MULTILINE)
SOURCE_SUFFIX = ".py"
TEST_FOLDERS = frozenset({"tests", "test"})
VERIFIER_SECONDS = 15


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


def _run_verifier(script: Path, payload: dict) -> list[str]:
    ran = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=VERIFIER_SECONDS,
        check=False,
    )
    if ran.returncode != 0:
        detail = ran.stderr.strip() or f"exit code {ran.returncode}"
        return [f"verifier `{script.name}` failed: {detail}"]
    answer = json.loads(ran.stdout)
    return list(answer.get("findings", []))


def build(system_page: Path, skill_roots: list[Path], repo: Path | None) -> dict:
    """Every place where the code of the system at *system_page* and its pages disagree on what module holds what."""
    findings: list[str] = []
    placed: list[Placed] = []
    roots: list[str] = []
    home = system_page.parent
    pages = _pages(system_page)
    verifiers: dict[str, list[dict]] = {}
    for page in pages:
        name = page.relative_to(home).as_posix()
        found = contract.build(page, skill_roots, repo)
        findings += [f"`{name}`: {finding}" for finding in found["findings"]]
        code = found.get("code")
        if code:
            roots = code["roots"]
            placed += [Placed(name, path.removesuffix(SOURCE_SUFFIX)) for path in code["paths"]]
        page_entry = {
            "page": name,
            "title": found.get("title", ""),
            "paths": code["paths"] if code else [],
            "claims": found.get("claims", []),
        }
        for verifier in found.get("verifiers", []):
            verifiers.setdefault(verifier["script"], []).append(page_entry)
    if repo is None or not roots:
        findings += guard.check_system(system_page, pages, repo, roots)
        if not findings:
            findings.append(f"no folder of `.agent-checks.toml` is mapped to `{system_page.stem}`, so no code is held to its pages")
        return {"system": system_page.stem, "roots": roots, "modules": [], "findings": list(dict.fromkeys(findings))}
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
    for script_path, page_entries in sorted(verifiers.items()):
        findings += _run_verifier(
            Path(script_path),
            {"repo": str(repo), "roots": roots, "system": system_page.stem, "pages": page_entries},
        )
    findings += guard.check_system(system_page, pages, repo, roots)
    return {
        "system": system_page.stem,
        "roots": roots,
        "modules": [{"page": one.page, "module": one.module, "found": homes[one.module] is not None} for one in by_module.values()],
        "findings": list(dict.fromkeys(findings)),
    }
