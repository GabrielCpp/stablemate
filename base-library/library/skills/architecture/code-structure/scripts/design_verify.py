#!/usr/bin/env python3
"""Verify code-structure pattern claims against Python ASTs under mapped system roots."""

from __future__ import annotations

import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SOURCE_SUFFIX = ".py"
TEST_FOLDERS = frozenset({"tests", "test"})
ABSTRACT_BASES = frozenset({"ABC", "Protocol"})
POLYMORPHISM_TOKENS = ("strategy", "template method", "polymorphism", "state", "command")
FACTORY_TOKENS = ("factory", "abstract factory")
NULL_OBJECT_TOKENS = ("null object",)
SINGLE_OWNER_TOKENS = ("single owner", "canonical")


@dataclass(frozen=True)
class SourceFile:
    rel: str
    path: Path
    tree: ast.Module


def _is_test(path: Path) -> bool:
    return path.name.startswith("test_") or path.name == "conftest.py" or bool(TEST_FOLDERS & set(path.parts))


def _snake(name: str) -> str:
    step = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    step = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", step)
    return re.sub(r"[^a-z0-9]+", "_", step.lower()).strip("_")


def _load_sources(repo: Path, roots: list[str], findings: list[str]) -> list[SourceFile]:
    sources: list[SourceFile] = []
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
            text = file.read_text(encoding="utf-8")
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                findings.append(f"`{rel}`: syntax error at line {exc.lineno}: {exc.msg}")
                continue
            sources.append(SourceFile(rel, file, tree))
    return sources


def _base_names(node: ast.ClassDef) -> set[str]:
    names: set[str] = set()
    for base in node.bases:
        if isinstance(base, ast.Name):
            names.add(base.id)
        elif isinstance(base, ast.Attribute):
            names.add(base.attr)
        elif isinstance(base, ast.Subscript):
            if isinstance(base.value, ast.Name):
                names.add(base.value.id)
            elif isinstance(base.value, ast.Attribute):
                names.add(base.value.attr)
    return names


def _is_abstract(node: ast.ClassDef) -> bool:
    if _base_names(node) & ABSTRACT_BASES:
        return True
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in item.decorator_list:
                if isinstance(dec, ast.Name) and dec.id == "abstractmethod":
                    return True
                if isinstance(dec, ast.Attribute) and dec.attr == "abstractmethod":
                    return True
    return False


def _fill_values(fills: dict[str, list[str]], *keys: str) -> list[str]:
    wanted = {key.casefold() for key in keys}
    values: list[str] = []
    for role, names in fills.items():
        if role.casefold() in wanted:
            values.extend(names)
    return values


def _claim_matches(claim: dict, tokens: tuple[str, ...]) -> bool:
    haystack = " ".join(
        [
            claim.get("text", ""),
            *(citation.get("section", "") for citation in claim.get("citations", [])),
        ]
    ).casefold()
    return any(token in haystack for token in tokens)


def _allowed_location(rel: str, func_name: str, allowed_names: set[str]) -> bool:
    if not allowed_names:
        return False
    stem = Path(rel).stem.casefold()
    func = func_name.casefold()
    rel_lower = rel.casefold()
    for raw in allowed_names:
        norm = raw.casefold()
        snake = _snake(raw)
        if func in (norm, snake) or stem in (norm, snake) or rel_lower.endswith(f"/{snake}.py") or rel_lower.endswith(f"/{norm}"):
            return True
    return False


def _variant_tokens(variants: list[str], base_names: list[str]) -> set[str]:
    base_words = {word for name in base_names for word in _snake(name).split("_") if word}
    tokens: set[str] = set()
    for variant in variants:
        snake = _snake(variant)
        if snake:
            tokens.add(snake)
        parts = [part for part in snake.split("_") if part and part not in base_words]
        if parts:
            tokens.add("_".join(parts))
            if len(parts[0]) >= 2:
                tokens.add(parts[0])
    return tokens


def _iter_functions(tree: ast.Module) -> list[tuple[str, ast.AST]]:
    blocks: list[tuple[str, ast.AST]] = [("<module>", tree)]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            blocks.append((node.name, node))
    return blocks


def _string_comparisons(node: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Compare):
            for comparator in child.comparators:
                if isinstance(comparator, ast.Constant) and isinstance(comparator.value, str):
                    found.append((child.lineno, comparator.value.casefold()))
                elif isinstance(comparator, (ast.Tuple, ast.List, ast.Set)):
                    for elt in comparator.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            found.append((child.lineno, elt.value.casefold()))
        elif isinstance(child, ast.MatchValue):
            if isinstance(child.value, ast.Constant) and isinstance(child.value.value, str):
                found.append((child.lineno, child.value.value.casefold()))
    return found


def _isinstance_targets(node: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == "isinstance":
            if len(child.args) >= 2:
                arg = child.args[1]
                targets = arg.elts if isinstance(arg, ast.Tuple) else [arg]
                for target in targets:
                    if isinstance(target, ast.Name):
                        found.append((child.lineno, target.id))
                    elif isinstance(target, ast.Attribute):
                        found.append((child.lineno, target.attr))
    return found


def _check_polymorphism(page_name: str, claim: dict, sources: list[SourceFile], findings: list[str]) -> None:
    fills = claim.get("fills", {})
    bases = _fill_values(fills, "Base", "Interface", "Abstract", "Strategy", "Product")
    variants = _fill_values(fills, "Variants", "Variant", "Concrete", "Strategies", "Subclasses", "Implementations")
    allowed = set(_fill_values(fills, "Factory", "Chooser", "Registry", "Creator", "Composition Root"))
    if not bases:
        return
    classes: dict[str, list[tuple[SourceFile, ast.ClassDef]]] = {}
    for src in sources:
        for node in ast.walk(src.tree):
            if isinstance(node, ast.ClassDef):
                classes.setdefault(node.name, []).append((src, node))
    for base in bases:
        defs = classes.get(base, [])
        if not defs:
            findings.append(f"`{page_name}`: polymorphism base `{base}` is not defined in mapped code")
            continue
        if not any(_is_abstract(node) for _, node in defs):
            findings.append(f"`{page_name}`: `{base}` must be an `ABC` or `Protocol` with abstract methods")
    for variant in variants:
        defs = classes.get(variant, [])
        if not defs:
            findings.append(f"`{page_name}`: variant `{variant}` is not defined in mapped code")
            continue
        if not any(_base_names(node) & set(bases) for _, node in defs):
            findings.append(f"`{page_name}`: variant `{variant}` must subclass `{bases[0]}`")
    variant_set = set(variants)
    tokens = _variant_tokens(variants, bases)
    for src in sources:
        for func_name, block in _iter_functions(src.tree):
            if func_name == "<module>" or _allowed_location(src.rel, func_name, allowed):
                continue
            for lineno, target in _isinstance_targets(block):
                if target in variant_set:
                    findings.append(
                        f"`{src.rel}:{lineno}`: `isinstance(..., {target})` leaks variant type outside `{', '.join(sorted(allowed)) or 'Factory'}`"
                    )
            if tokens:
                matched = sorted({val for _, val in _string_comparisons(block) if val in tokens})
                if len(matched) >= 1 and (len(matched) >= 2 or not allowed or any(tok in matched for tok in tokens)):
                    if _has_branch_on_tokens(block, tokens):
                        findings.append(
                            f"`{src.rel}` `{func_name}`: branches on variant string(s) `{', '.join(matched)}` outside declared Factory/Chooser"
                        )


def _has_branch_on_tokens(node: ast.AST, tokens: set[str]) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.If):
            if any(val in tokens for _, val in _string_comparisons(child.test)):
                return True
        elif isinstance(child, ast.Match):
            if any(val in tokens for _, val in _string_comparisons(child)):
                return True
    return False


def _check_factory(page_name: str, claim: dict, sources: list[SourceFile], findings: list[str]) -> None:
    fills = claim.get("fills", {})
    factories = set(_fill_values(fills, "Factory", "Creator", "Chooser", "Registry"))
    concretes = set(_fill_values(fills, "Concrete", "Variants", "Variant", "Products", "Implementations"))
    if not factories or not concretes:
        return
    factory_found = False
    for src in sources:
        if _allowed_location(src.rel, "", factories):
            factory_found = True
        for node in ast.walk(src.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name in factories:
                    factory_found = True
    if not factory_found:
        findings.append(f"`{page_name}`: declared factory `{', '.join(sorted(factories))}` is not defined in mapped code")
    for src in sources:
        if _allowed_location(src.rel, "", factories):
            continue
        defining_here = {
            node.name for node in ast.walk(src.tree) if isinstance(node, ast.ClassDef) and node.name in concretes
        }
        for node in ast.walk(src.tree):
            if isinstance(node, ast.ImportFrom):
                imported = [alias.name for alias in node.names if alias.name in concretes and alias.name not in defining_here]
                if imported:
                    findings.append(
                        f"`{src.rel}:{node.lineno}`: imports concrete type(s) `{', '.join(imported)}` outside factory `{', '.join(sorted(factories))}`"
                    )
        for func_name, block in _iter_functions(src.tree):
            if func_name == "<module>" or _allowed_location(src.rel, func_name, factories):
                continue
            for child in ast.walk(block):
                if isinstance(child, ast.Call):
                    callee = (
                        child.func.id
                        if isinstance(child.func, ast.Name)
                        else child.func.attr
                        if isinstance(child.func, ast.Attribute)
                        else ""
                    )
                    if callee in concretes and callee not in defining_here:
                        findings.append(
                            f"`{src.rel}:{child.lineno}`: `{func_name}` instantiates `{callee}` directly instead of calling `{', '.join(sorted(factories))}`"
                        )


def _none_check_targets(node: ast.AST) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.If) and isinstance(child.test, ast.Compare):
            comp = child.test
            if any(isinstance(op, (ast.Is, ast.IsNot)) for op in comp.ops) and any(
                isinstance(val, ast.Constant) and val.value is None for val in comp.comparators
            ):
                if isinstance(comp.left, ast.Name):
                    hits.append((child.lineno, comp.left.id.casefold()))
                elif isinstance(comp.left, ast.Attribute):
                    hits.append((child.lineno, comp.left.attr.casefold()))
    return hits


def _check_null_object(page_name: str, claim: dict, sources: list[SourceFile], findings: list[str]) -> None:
    fills = claim.get("fills", {})
    bases = _fill_values(fills, "Base", "Interface", "Service", "Dependency")
    nulls = _fill_values(fills, "Null", "Noop", "NullObject", "Null Object")
    allowed = set(_fill_values(fills, "Factory", "Composition Root", "Chooser"))
    names = {_snake(name) for name in _fill_values(fills, "Dependency", "Field", "Name", "Base", "Interface")}
    if not bases and not nulls:
        return
    classes: dict[str, list[ast.ClassDef]] = {}
    for src in sources:
        for node in ast.walk(src.tree):
            if isinstance(node, ast.ClassDef):
                classes.setdefault(node.name, []).append(node)
    for null_cls in nulls:
        defs = classes.get(null_cls, [])
        if not defs:
            findings.append(f"`{page_name}`: Null Object `{null_cls}` is not defined in mapped code")
        elif bases and not any(_base_names(node) & set(bases) for node in defs):
            findings.append(f"`{page_name}`: Null Object `{null_cls}` must subclass `{bases[0]}`")
    if not names:
        return
    sites: dict[str, list[str]] = {}
    for src in sources:
        for func_name, block in _iter_functions(src.tree):
            if func_name == "<module>" or _allowed_location(src.rel, func_name, allowed):
                continue
            for lineno, target in _none_check_targets(block):
                if target in names:
                    sites.setdefault(target, []).append(f"{src.rel}:{lineno} ({func_name})")
    for target, locations in sites.items():
        if len(locations) >= 2:
            findings.append(
                f"`{page_name}`: scattered `None` checks on `{target}` across {len(locations)} call sites ({', '.join(locations[:3])}); inject `{', '.join(nulls) or 'Null Object'}` instead"
            )


def _check_single_owner(page_name: str, claim: dict, sources: list[SourceFile], findings: list[str]) -> None:
    fills = claim.get("fills", {})
    owners = set(_fill_values(fills, "Owner", "Module"))
    concepts = set(_fill_values(fills, "Concept", "Type", "Class"))
    if not owners or not concepts:
        return
    for src in sources:
        if _allowed_location(src.rel, "", owners):
            continue
        for node in ast.walk(src.tree):
            if isinstance(node, ast.ClassDef) and node.name in concepts:
                findings.append(
                    f"`{src.rel}:{node.lineno}`: defines `{node.name}` outside its single owner `{', '.join(sorted(owners))}`"
                )


def verify(payload: dict) -> dict:
    repo = Path(payload["repo"])
    roots = payload.get("roots", [])
    findings: list[str] = []
    sources = _load_sources(repo, roots, findings)
    for page in payload.get("pages", []):
        page_name = page.get("page", "")
        for claim in page.get("claims", []):
            if _claim_matches(claim, POLYMORPHISM_TOKENS):
                _check_polymorphism(page_name, claim, sources, findings)
            if _claim_matches(claim, FACTORY_TOKENS):
                _check_factory(page_name, claim, sources, findings)
            if _claim_matches(claim, NULL_OBJECT_TOKENS):
                _check_null_object(page_name, claim, sources, findings)
            if _claim_matches(claim, SINGLE_OWNER_TOKENS):
                _check_single_owner(page_name, claim, sources, findings)
    return {"findings": list(dict.fromkeys(findings))}


def main() -> int:
    print(json.dumps(verify(json.load(sys.stdin))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
