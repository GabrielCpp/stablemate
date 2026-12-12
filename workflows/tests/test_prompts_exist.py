"""Every `self.agent("prompts/…")` in the distribution names a file that is packaged.

A turn carrying a `label` writes its prompt in the state's own source, so there is no
file to find. `self.agent` is what checks those, at the moment it is called.
"""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

import workhorse_workflows

PACKAGE = Path(workhorse_workflows.__file__).parent

WORKFLOWS = ("author", "coder", "loop_runner", "research", "review_debt")


def _agent_prompts(source: Path) -> list[tuple[int, ast.expr]]:
    """Every `self.agent(...)`'s prompt argument in `source`, with its line number."""
    found: list[tuple[int, ast.expr]] = []
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    resolved = _roles_by_line(tree)
    flow = source.parent.name
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and fn.attr == "agent"):
            continue
        if not (isinstance(fn.value, ast.Name) and fn.value.id == "self"):
            continue
        if any(kw.arg == "label" for kw in node.keywords):
            continue
        if node.args:
            found.extend(
                (node.lineno, lit)
                for arg in _branches(node.args[0])
                for lit in _literalize(arg, resolved, flow, source)
            )
            continue
        for kw in node.keywords:
            if kw.arg == "prompt":
                found.extend(
                    (node.lineno, lit)
                    for arg in _branches(kw.value)
                    for lit in _literalize(arg, resolved, flow, source)
                )
    return found


def _roles_by_line(tree: ast.Module) -> dict[int, list[str]]:
    """Every `<name> = roles.turn(self, "<role>")` in the module, by the line it is on.

    A ternary of two such calls is both of their roles.
    """
    seen: dict[int, list[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        roles: list[str] = []
        for call in _branches(node.value):
            named = _turn_roles(call)
            if named is None:
                break
            roles.extend(named)
        else:
            seen[node.lineno] = roles
    return seen


def _turn_roles(call: ast.expr) -> list[str] | None:
    """The literal roles one `roles.turn(self, "<role>")` call can name, else None."""
    if not isinstance(call, ast.Call) or len(call.args) < 2:
        return None
    fn = call.func
    named_roles_turn = (
        isinstance(fn, ast.Attribute)
        and fn.attr == "turn"
        and isinstance(fn.value, ast.Name)
        and fn.value.id in {"roles", "role"}
    )
    if not named_roles_turn:
        return None
    roles: list[str] = []
    for arm in _branches(call.args[1]):
        if not (isinstance(arm, ast.Constant) and isinstance(arm.value, str)):
            return None
        roles.append(arm.value)
    return roles


def _table(arg: ast.expr, source: Path) -> list[ast.expr] | None:
    """`TABLE[key]`, where the module binds `TABLE` to a mapping of prompt paths, is each of its paths."""
    if not (isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Name)):
        return None
    module = ".".join(source.relative_to(PACKAGE.parent).with_suffix("").parts)
    table = getattr(importlib.import_module(module), arg.value.id, None)
    if not isinstance(table, dict):
        return None
    paths = [path for path in table.values() if isinstance(path, str)]
    if len(paths) != len(table):
        return None
    return [ast.Constant(value=path) for path in dict.fromkeys(paths)]


def _literalize(arg: ast.expr, resolved: dict[int, list[str]], flow: str, source: Path) -> list[ast.expr]:
    """`turn.prompt` → the envelope paths of the nearest preceding `roles.turn(…)`; `TABLE[key]` → each path of the table."""
    paths = _table(arg, source)
    if paths is not None:
        return paths
    is_turn_prompt = (
        isinstance(arg, ast.Attribute)
        and arg.attr == "prompt"
        and isinstance(arg.value, ast.Name)
        and arg.value.id == "turn"
    )
    if not is_turn_prompt:
        return [arg]
    before = [line for line in resolved if line <= arg.lineno]
    if not before:
        return [arg]
    return [
        ast.Constant(value=f"{flow}/prompts/{role}.md") for role in resolved[max(before)]
    ]


def _branches(arg: ast.expr) -> list[ast.expr]:
    """The prompt expressions one call site can render — both arms of a ternary, else one."""
    if isinstance(arg, ast.IfExp):
        return [*_branches(arg.body), *_branches(arg.orelse)]
    return [arg]


def _sites() -> list[tuple[str, Path, int, ast.expr]]:
    sites: list[tuple[str, Path, int, ast.expr]] = []
    for name in WORKFLOWS:
        for source in sorted((PACKAGE / name).rglob("*.py")):
            for lineno, arg in _agent_prompts(source):
                sites.append((name, source, lineno, arg))
    return sites


SITES = _sites()


def test_the_sweep_found_turns_in_every_workflow() -> None:
    """The guard against a walker that silently matches nothing."""
    by_workflow = {name: 0 for name in WORKFLOWS}
    for name, _source, _lineno, _arg in SITES:
        by_workflow[name] += 1
    assert all(by_workflow.values()), by_workflow


@pytest.mark.parametrize(
    ("workflow", "source", "lineno", "arg"),
    SITES,
    ids=[f"{name}:{source.stem}:{lineno}" for name, source, lineno, _arg in SITES],
)
def test_the_prompt_file_is_there(
    workflow: str, source: Path, lineno: int, arg: ast.expr
) -> None:
    assert isinstance(arg, ast.Constant) and isinstance(arg.value, str), (
        f"{source}:{lineno}: prompt is not a literal, so this check cannot see it"
    )
    prompt = PACKAGE / workflow / arg.value
    assert prompt.is_file(), f"{source}:{lineno}: no such prompt {prompt}"
