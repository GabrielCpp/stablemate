"""A prompt helper that tells the static graph reader which path it resolves to, and the reading of the paths a call names."""
from __future__ import annotations

import ast
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Generic, ParamSpec, TypeVar, cast

from workhorse.pyflow.errors import PyflowError

if TYPE_CHECKING:
    from workhorse.pyflow.workflow import Workflow

P = ParamSpec("P")
R = TypeVar("R")


class PromptResolver(Generic[P, R]):
    """A helper a state binds a local to, whose prompt path a static read names from the call's string literals."""

    def __init__(self, fn: Callable[P, R], path_of: Callable[..., str]) -> None:
        self._fn = fn
        self._path_of = path_of
        self.__doc__ = fn.__doc__
        self.__name__ = getattr(fn, "__name__", type(fn).__name__)
        self.__wrapped__ = fn

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        return self._fn(*args, **kwargs)

    def prompt_path(self, cls: type, *literals: str) -> str:
        """The path the helper resolves to for `cls`, given the string literals its call was written with."""
        return self._path_of(cls, *literals)


def resolves_prompt(
    path_of: Callable[..., str],
) -> Callable[[Callable[P, R]], PromptResolver[P, R]]:
    """Mark a helper whose result a state passes to `self.agent(...)`.

    `path_of(cls, *literals)` receives the workflow class and the string constants of the
    call, in order, and returns the prompt path the helper would resolve at run time. The
    graph reader, `dot` and `--dry-run` then name that prompt instead of reporting a local
    they cannot read.
    """

    def wrap(fn: Callable[P, R]) -> PromptResolver[P, R]:
        return PromptResolver(fn, path_of)

    return wrap


def dotted_name(node: ast.expr) -> str | None:
    """`self.call` for an Attribute chain of plain names, else None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None

def prompt_literals(cls: type[Workflow], call: ast.Call, scope: ast.AST) -> list[str]:
    """Every prompt path the first positional argument can be, when the source says so.

    A bare string is one, a ternary of strings is each of its arms, a module constant is its value,
    and a subscript of a module mapping of strings is the value its key names, or each value when the key is not a constant.
    A local bound in `scope` to a call of a `PromptResolver` is the path that resolver declares for the call's literals,
    and a local bound to a ternary of such calls is each arm's path.
    """
    if not call.args:
        return []
    found: list[str] = []
    stack: list[ast.expr] = [call.args[0]]
    while stack:
        expr = stack.pop(0)
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            found.append(expr.value)
        elif isinstance(expr, ast.IfExp):
            stack[:0] = [expr.body, expr.orelse]
        elif isinstance(expr, ast.Name) and isinstance(value := _module_constant(cls, expr.id), str):
            found.append(value)
        elif resolved := _resolved_prompts(cls, expr, scope):
            found.extend(resolved)
        elif isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
            named = _module_constant(cls, expr.value.id)
            if not isinstance(named, dict) or not named:
                return []
            mapping = cast("dict[object, object]", named)
            values = {key: value for key, value in mapping.items() if isinstance(value, str)}
            if len(values) != len(mapping):
                return []
            key = _module_value(cls, expr.slice)
            found.extend([values[key]] if key in values else dict.fromkeys(values.values()))
        else:
            return []
    return found


def _resolved_prompts(cls: type[Workflow], expr: ast.expr, scope: ast.AST) -> list[str]:
    """The paths a `PromptResolver` declares for the local `expr` reads, one per call `scope` bound that local to.

    Empty unless every such call resolves.
    """
    local = expr.value if isinstance(expr, ast.Attribute) else expr
    if not isinstance(local, ast.Name):
        return []
    paths: list[str] = []
    for call in _local_calls(scope, local.id):
        resolver = _module_value(cls, call.func)
        if not isinstance(resolver, PromptResolver):
            return []
        literals = [
            arg.value for arg in call.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        ]
        try:
            paths.append(resolver.prompt_path(cls, *literals))
        except (TypeError, ValueError, PyflowError):
            return []
    return paths


def _local_calls(scope: ast.AST, name: str) -> list[ast.Call]:
    """The calls `name = <call>(...)` binds in `scope`, each arm when it binds a ternary of calls, else none."""
    for node in ast.walk(scope):
        if not isinstance(node, ast.Assign):
            continue
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name) or node.targets[0].id != name:
            continue
        value = node.value
        if isinstance(value, ast.Call):
            return [value]
        arms = _ternary_arms(value)
        if arms and all(isinstance(arm, ast.Call) for arm in arms):
            return [arm for arm in arms if isinstance(arm, ast.Call)]
    return []


def _ternary_arms(expr: ast.expr) -> list[ast.expr]:
    """The arms of a ternary, nested ones flattened, else empty."""
    if not isinstance(expr, ast.IfExp):
        return []
    return [
        arm
        for branch in (expr.body, expr.orelse)
        for arm in (_ternary_arms(branch) or [branch])
    ]


def _module_constant(cls: type[Workflow], name: str) -> object:
    """The value `name` is bound to at the top of the module that defines `cls`, else None."""
    module = sys.modules.get(cls.__module__)
    return getattr(module, name, None) if module is not None else None


def _module_value(cls: type[Workflow], expr: ast.expr) -> object:
    """The value a literal or a dotted module name stands for in the module that defines `cls`, else None."""
    if isinstance(expr, ast.Constant):
        return expr.value
    dotted = dotted_name(expr)
    if not dotted:
        return None
    head, *rest = dotted.split(".")
    target = _module_constant(cls, head)
    for attr in rest:
        target = getattr(target, attr, None)
    return target


def text_title(text: str) -> str:
    """The first Markdown heading of a prompt written in the state's own source."""
    for line in text.splitlines():
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            return title.split(" — ", 1)[-1] if " — " in title else title
    return ""


def prompt_title(prompt: str, workflow_dir: Path | None) -> str:
    """The first Markdown heading of the prompt at `prompt`, else empty."""
    path = Path(prompt)
    if not path.is_absolute():
        if workflow_dir is None:
            return ""
        path = workflow_dir / path
    return text_title(path.read_text(encoding="utf-8")) if path.is_file() else ""


__all__ = ["PromptResolver", "dotted_name", "prompt_literals", "prompt_title", "resolves_prompt", "text_title"]
