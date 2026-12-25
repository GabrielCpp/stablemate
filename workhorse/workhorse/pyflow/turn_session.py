"""Read from a state's source which agent session a turn runs on, and whether the turn opens it."""
from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from workhorse.pyflow.prompts import dotted_name

Use = Literal["new", "opens", "continues", "either"]


@dataclass(frozen=True)
class TurnSession:
    """The session of one turn: the chain it is kept on, and what the turn does to it."""

    use: Use = "new"
    chain: str = ""

    @property
    def caption(self) -> str:
        """The line a diagram shows for this session."""
        kept = f"session {self.chain}"
        return {
            "new": "NEW session each time",
            "opens": f"CREATES {kept}",
            "continues": f"REUSES {kept}",
            "either": f"CREATES {kept}, REUSES it when the turn comes back",
        }[self.use]


@dataclass(frozen=True)
class _Scope:
    """One function's source, the names its module holds and the class its `self` is."""

    tree: ast.AST
    names: Mapping[str, object]
    cls: type

    def assigned(self, name: str) -> ast.expr | None:
        """What the source binds the local `name` to."""
        for node in ast.walk(self.tree):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            if any(isinstance(target, ast.Name) and target.id == name for target in targets):
                return node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        return None

    def function(self, ref: ast.expr) -> object:
        """The function or property `ref` names, on the class or in the module."""
        dotted = dotted_name(ref) or ""
        if dotted.startswith("self."):
            found = getattr(self.cls, dotted.removeprefix("self."), None)
            return found.fget if isinstance(found, property) else found
        return self.names.get(dotted)

    def of(self, fn: Callable[..., object]) -> _Scope | None:
        """The scope of another function, or None when its source cannot be read."""
        try:
            tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        except (OSError, TypeError, SyntaxError):
            return None
        return _Scope(tree, getattr(fn, "__globals__", {}), self.cls)

    def returns(self) -> Iterator[ast.expr]:
        """Each value the function returns."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Return) and node.value is not None:
                yield node.value


def turn_session(cls: type, call: ast.Call, tree: ast.AST, names: Mapping[str, object]) -> TurnSession:
    """The session of the `self.agent` turn `call` makes inside `tree`."""
    scope = _Scope(tree, names, cls)
    key, resets = _session_option(call, scope)
    if key is None or resets:
        return TurnSession()
    chain = _chain(key, scope)
    reset = _reset(tree)
    if reset == "always":
        return TurnSession()
    if reset == "sometimes":
        return TurnSession("either", chain)
    return TurnSession(_branch(call, scope), chain)


def _session_option(call: ast.Call, scope: _Scope) -> tuple[ast.expr | None, bool]:
    """The key `session=` is given, directly or through `**options`, and whether the options' own function resets it."""
    for keyword in call.keywords:
        if keyword.arg == "session":
            return keyword.value, False
        if keyword.arg is not None:
            continue
        options = scope.assigned(keyword.value.id) if isinstance(keyword.value, ast.Name) else keyword.value
        if isinstance(options, ast.Dict) and (key := _entry(options)) is not None:
            return key, False
        if isinstance(options, ast.Call) and callable(fn := scope.function(options.func)) and (made := scope.of(fn)):
            for value in made.returns():
                key = _entry(value) if isinstance(value, ast.Dict) else None
                if key is not None:
                    return _argument(fn, options, key), _reset(made.tree) == "always"
    return None, False


def _entry(options: ast.Dict) -> ast.expr | None:
    """The value under `session` in a literal dict of options."""
    pairs = zip(options.keys, options.values, strict=True)
    return next((value for key, value in pairs if isinstance(key, ast.Constant) and key.value == "session"), None)


def _argument(fn: Callable[..., object], call: ast.Call, key: ast.expr) -> ast.expr:
    """What `call` passes for the parameter `key` names, else `key` itself."""
    if not isinstance(key, ast.Name):
        return key
    given = dict(zip(inspect.signature(fn).parameters, call.args, strict=False))
    given |= {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg}
    return given.get(key.id, key)


def _chain(key: ast.expr, scope: _Scope) -> str:
    """The fixed start of a chain's name, with an ellipsis for the part each item fills in."""
    if isinstance(key, ast.Constant):
        return str(key.value)
    if isinstance(key, ast.JoinedStr):
        head = key.values[0] if key.values else None
        return f"{head.value}…" if isinstance(head, ast.Constant) else "…"
    if isinstance(key, ast.Name) and (value := scope.assigned(key.id)) is not None:
        return _chain(value, scope)
    fn = scope.function(key.func if isinstance(key, ast.Call) else key)
    made = scope.of(fn) if callable(fn) else None
    value = next(made.returns(), None) if made else None
    return _chain(value, made) if made and value is not None else "…"


def _reset(tree: ast.AST) -> Literal["never", "sometimes", "always"]:
    """Whether the source ends the chain before its turn: on every path, on some, or on none."""
    if not _calls(tree, "reset_session"):
        return "never"
    guarded = any(_calls(node, "reset_session") for node in ast.walk(tree) if isinstance(node, ast.If))
    return "sometimes" if guarded else "always"


def _branch(call: ast.Call, scope: _Scope) -> Use:
    """What the `if` around or before the turn says of its chain, when that `if` asks `chain_session`."""
    for block in _blocks(scope.tree):
        for index, node in enumerate(block):
            if not isinstance(node, ast.If):
                continue
            test = scope.assigned(node.test.id) if isinstance(node.test, ast.Name) else node.test
            if test is None or not _calls(test, "chain_session"):
                continue
            absent = isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not)
            leaves = isinstance(node.body[-1], (ast.Return, ast.Raise))
            if _holds(node.body, call):
                return "opens" if absent else "continues"
            if _holds([*node.orelse, *(block[index + 1 :] if leaves else [])], call):
                return "continues" if absent else "opens"
    return "either"


def _blocks(tree: ast.AST) -> Iterator[list[ast.stmt]]:
    """Each run of statements that follow one another."""
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if isinstance(block, list):
                yield block


def _holds(body: list[ast.stmt], call: ast.Call) -> bool:
    return any(node is call for statement in body for node in ast.walk(statement))


def _calls(tree: ast.AST, method: str) -> bool:
    return any(
        isinstance(node, ast.Call) and (dotted_name(node.func) or "").rsplit(".", 1)[-1] == method
        for node in ast.walk(tree)
    )


__all__ = ["TurnSession", "turn_session"]
