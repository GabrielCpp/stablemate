"""Core Spine discovery and pre-story book health gate on the base checkout."""
from __future__ import annotations

import ast
import hashlib
import logging
import re
from pathlib import Path

from ostler.layered.shelf import is_layered
from pydantic import Field

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import book_dir, booked_services, leaf_service, service_package
from workhorse_workflows.coder.qa.nodes import book_run
from workhorse_workflows.coder.qa.reports import gate
from workhorse_workflows.coder.qa.stack import ensure_stack, release_copy, stack_target
from workhorse_workflows.coder.role.result import CoderResult
from workhorse_workflows.kit import find_book_root
from workhorse_workflows.kit.qa.runner import copy_lease

CORE_SPINE_ATTR = "CORE_SPINE"
_EXACT_SPINE_TOKENS = frozenset(
    {
        ("sign", "in"),
        ("signin",),
        ("real", "sign", "in"),
        ("real", "signin"),
    }
)


class BookHealth(CoderResult):
    """`check_book_health`: whether every service book's Core Spine passed on the base checkout."""

    healthy: bool = True
    checked: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)


def _tokens(name: str) -> list[str]:
    step = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    step = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", step)
    return [part for part in re.split(r"[^a-z0-9]+", step.lower()) if part]


def _is_core_spine_name(name: str) -> bool:
    tokens = _tokens(name)
    token_set = set(tokens)
    if "u0" in token_set:
        return True
    if {"core", "spine"} <= token_set or {"auth", "smoke"} <= token_set:
        return True
    if {"sign", "in", "smoke"} <= token_set or {"signin", "smoke"} <= token_set:
        return True
    return tuple(tokens) in _EXACT_SPINE_TOKENS


def _book_folder(service: str, root: Path, package: str = "") -> Path | None:
    if package:
        folder = root / book_dir(package, service)
        return folder if folder.is_dir() else None
    if service.startswith("services."):
        folder = root / Path(*service.split("."))
        return folder if folder.is_dir() else None
    direct = root / "services" / service
    if direct.is_dir():
        return direct
    services_root = root / "services"
    if services_root.is_dir():
        leaf = leaf_service(service)
        for match in sorted(services_root.glob(f"*/{leaf}")):
            if match.is_dir():
                return match
    return None


def _declared_core_spine(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    for node in tree.body:
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == CORE_SPINE_ATTR for t in node.targets):
                value = node.value
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == CORE_SPINE_ATTR:
                value = node.value
        if value is None:
            continue
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            continue
        if isinstance(parsed, str) and parsed.strip():
            return [parsed.strip()]
        if isinstance(parsed, (list, tuple)):
            return [str(item).strip() for item in parsed if str(item).strip()]
    return []


def _scenario_id(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    for deco in node.decorator_list:
        if not isinstance(deco, ast.Call):
            continue
        func_name = deco.func.attr if isinstance(deco.func, ast.Attribute) else getattr(deco.func, "id", "")
        if func_name != "scenario":
            continue
        for kw in deco.keywords:
            if kw.arg == "id" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                return kw.value.value
        return node.name
    return None


def _discovered_in_file(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    in_entry_folder = bool({"entries", "journeys", "proving"} & set(path.parts))
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            base_names = {ast.unparse(base).split(".")[-1] for base in node.bases}
            if (base_names & {"Entry", "Journey"} or in_entry_folder) and _is_core_spine_name(node.name):
                found.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scen = _scenario_id(node)
            if scen and (_is_core_spine_name(scen) or _is_core_spine_name(node.name)):
                found.append(scen)
    return found


def core_spine_entries(service: str, root: Path, *, package: str = "") -> list[str]:
    """Discover the Core Spine / auth smoke entry names declared by *service*'s book under *root*."""
    folder = _book_folder(service, root, package)
    if folder is None:
        return []
    priority = [
        folder / "service.py",
        folder / "proving" / "scenarios.py",
        *sorted(folder.glob("*/service.py")),
    ]
    declared: list[str] = []
    for candidate in priority:
        if candidate.is_file():
            declared.extend(_declared_core_spine(candidate))
    if declared:
        return list(dict.fromkeys(declared))

    discovered: list[str] = []
    ordered_files = [p for p in priority if p.is_file()]
    for py_file in sorted(folder.rglob("*.py")):
        if "__pycache__" in py_file.parts or py_file.name.startswith("test_"):
            continue
        if py_file not in ordered_files:
            ordered_files.append(py_file)
    for py_file in ordered_files:
        discovered.extend(_discovered_in_file(py_file))
    return list(dict.fromkeys(discovered))


def with_core_spine(
    service: str,
    entries: list[str],
    repo_dir: str = "",
    workspace: str = "",
    *,
    module: str = "",
) -> list[str]:
    """Prepend *service*'s Core Spine entries to *entries* (deduped) when the book declares any."""
    root = find_book_root(repo_dir)
    package = module.rsplit(".", 1)[0] if module and "." in module else service_package(repo_dir, workspace, service)
    spine = core_spine_entries(service, root, package=package)
    return list(dict.fromkeys([*spine, *entries]))


def _healthy_stub(*_args: object, **_kwargs: object) -> BookHealth:
    return BookHealth(healthy=True)


@blueprint.node(stub=_healthy_stub)
def check_book_health(
    logger: logging.Logger,
    run_dir: str = "",
    services: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> BookHealth:
    """Run each covered service book's Core Spine on the base checkout before Story 1."""
    root = find_book_root(repo_dir)
    candidates = list(services) if services is not None else booked_services(repo_dir, workspace)
    targets: list[tuple[str, str, list[str]]] = []
    for name in candidates:
        package = service_package(repo_dir, workspace, name)
        spine = core_spine_entries(name, root, package=package)
        if spine:
            targets.append((name, package, spine))
    if not targets:
        logger.info("no service book declares a Core Spine entry; skipping pre-run book health play")
        return BookHealth(healthy=True)

    lease = copy_lease("health", hashlib.sha256(str(run_dir).encode()).hexdigest()[:12])
    target = stack_target(
        logger,
        story="book-health",
        lease=lease,
        repo_dir=repo_dir,
        services=[name for name, _, _ in targets],
    )
    stack = ensure_stack(logger, target, repo_dir=repo_dir)
    if stack.ready == "no":
        release_copy(logger, target, repo_dir=repo_dir)
        problem = gate(
            "the book health stack",
            f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}",
        )
        return BookHealth(healthy=False, problems=[problem])

    checked: list[str] = []
    problems: list[str] = []
    try:
        for idx, (name, package, spine) in enumerate(targets):
            out_dir = str(Path(run_dir) / "book-health" / name.replace("/", "_")) if run_dir else str(root / "book-health")
            layered = is_layered(root / book_dir(package, name))
            logger.info("checking Core Spine %s of %s", ", ".join(spine), name, extra={"activity": True})
            play = book_run(
                logger,
                name,
                spine if layered else [],
                target.copy_of(name).lease,
                out_dir,
                [] if layered else spine,
                idx == 0,
                repo_dir=repo_dir,
                workspace=workspace,
            )
            checked.append(f"{name}: {', '.join(spine)}")
            if play.exit_code != 0:
                problems.append(gate(f"book health {name}", play.output))
    finally:
        release_copy(logger, target, repo_dir=repo_dir)
    return BookHealth(healthy=not problems, checked=checked, problems=problems)


__all__ = ["BookHealth", "CORE_SPINE_ATTR", "check_book_health", "core_spine_entries", "with_core_spine"]
