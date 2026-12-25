"""Read from a function's source which `if` each call sits under, and on which side of it."""
from __future__ import annotations

import ast
import copy
from collections.abc import Generator, Iterable, Iterator, Sequence
from dataclasses import dataclass

_ENDS = (ast.Return, ast.Raise, ast.Continue, ast.Break)
_LONGEST = 60
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Guard:
    """One side of one `if`: the condition, where it stands, and which sides end the state."""

    condition: str
    at: tuple[str, int, int]
    holds: bool = True
    ends_if_true: bool = False
    ends_if_false: bool = False


Guarded = tuple[ast.Call, tuple[Guard, ...]]
_Alternative = tuple[str, ast.pattern | ast.excepthandler, list[ast.stmt]]


@dataclass(frozen=True)
class _Reader:
    """How one function is read: its name, and whether a `return` in it ends the state."""

    name: str
    returns_end: bool

    def block(self, body: Sequence[ast.stmt], held: tuple[Guard, ...]) -> Iterator[Guarded]:
        """Each call of statements that follow one another. What follows a side that left sits on the other side."""
        for statement in body:
            if isinstance(statement, ast.If):
                yield from self.expression(statement.test, held)
                yes, no = self.sides(_said(statement.test), statement, statement.body, statement.orelse)
                yield from self.block(statement.body, (*held, yes))
                yield from self.block(statement.orelse, (*held, no))
                held = self.after(held, yes, no, statement.body, statement.orelse)
            elif isinstance(statement, ast.Match):
                yield from self.expression(statement.subject, held)
                held = yield from self.alternatives(_cases(statement), held)
            elif isinstance(statement, ast.Try):
                yield from self.block([*statement.body, *statement.orelse], held)
                after = yield from self.alternatives(_handlers(statement), held)
                yield from self.block(statement.finalbody, held)
                held = after
            elif isinstance(statement, (*_SCOPES, ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                for child in ast.iter_child_nodes(statement):
                    if not isinstance(child, ast.stmt):
                        yield from self.expression(child, held)
                yield from self.block(statement.body, held)
                yield from self.block(getattr(statement, "orelse", []), held)
            else:
                yield from self.expression(statement, held)

    def alternatives(
        self, tried: Iterable[_Alternative], held: tuple[Guard, ...]
    ) -> Generator[Guarded, None, tuple[Guard, ...]]:
        """Each call of the bodies tried in turn. Returns what the statements after them sit under."""
        after, all_left = held, True
        for condition, node, body in tried:
            if not condition:
                yield from self.block(body, held)
                break
            yes, no = self.sides(condition, node, body, [])
            yield from self.block(body, (*held, yes))
            held = (*held, no)
            all_left = all_left and _ends(body)
            after = held if all_left else after
        return after

    def expression(self, node: ast.AST, held: tuple[Guard, ...]) -> Iterator[Guarded]:
        """Each call of one expression, with the sides of the conditional expressions in it."""
        if isinstance(node, ast.IfExp):
            yield from self.expression(node.test, held)
            yes, no = self.sides(_said(node.test), node, [], [])
            yield from self.expression(node.body, (*held, yes))
            yield from self.expression(node.orelse, (*held, no))
            return
        if isinstance(node, ast.Call):
            yield node, held
        for child in ast.iter_child_nodes(node):
            yield from self.expression(child, held)

    def sides(
        self,
        condition: str,
        node: ast.expr | ast.stmt | ast.pattern | ast.excepthandler,
        body: Sequence[ast.stmt],
        orelse: Sequence[ast.stmt],
    ) -> tuple[Guard, Guard]:
        """The two sides of the condition at `node`."""
        at = (self.name, node.lineno, node.col_offset)
        ends = self.ends_state(body), self.ends_state(orelse)
        return Guard(condition, at, True, *ends), Guard(condition, at, False, *ends)

    def ends_state(self, body: Sequence[ast.stmt]) -> bool:
        """Whether the state is over once `body` ran."""
        return _ends(body, (ast.Return, ast.Raise) if self.returns_end else (ast.Raise,))

    @staticmethod
    def after(
        held: tuple[Guard, ...], yes: Guard, no: Guard, body: Sequence[ast.stmt], orelse: Sequence[ast.stmt]
    ) -> tuple[Guard, ...]:
        """What the statements after an `if` sit under: the side that did not leave."""
        if _ends(body) == _ends(orelse):
            return held
        return (*held, no if _ends(body) else yes)


class _Names(ast.NodeTransformer):
    """Reads a value a condition keeps under a name as that name."""

    def visit_NamedExpr(self, node: ast.NamedExpr) -> ast.expr:
        return node.target


def _said(condition: ast.expr) -> str:
    """A condition as a diagram words it, cut where it runs long."""
    text = ast.unparse(_Names().visit(copy.deepcopy(condition)))
    return text if len(text) <= _LONGEST else f"{text[:_LONGEST].rstrip()}…"


def _cases(match: ast.Match) -> Iterator[_Alternative]:
    """The cases of a `match`, the one that takes anything with no condition."""
    subject = ast.unparse(match.subject)
    for case in match.cases:
        anything = isinstance(case.pattern, ast.MatchAs) and case.pattern.pattern is None
        tested = [] if anything else [f"{subject} is {ast.unparse(case.pattern)}"]
        tested += [_said(case.guard)] if case.guard else []
        yield " and ".join(tested), case.pattern, case.body


def _handlers(tried: ast.Try) -> Iterator[_Alternative]:
    """The `except` arms of a `try`."""
    for handler in tried.handlers:
        raised = ast.unparse(handler.type) if handler.type else "any error"
        yield f"{raised} raised", handler, handler.body


def _ends(body: Sequence[ast.stmt], kinds: tuple[type[ast.stmt], ...] = _ENDS) -> bool:
    """Whether nothing after `body` in its own block can run."""
    last = body[-1] if body else None
    if isinstance(last, ast.If):
        return _ends(last.body, kinds) and _ends(last.orelse, kinds)
    return isinstance(last, kinds)


def call_guards(tree: ast.AST, *, returns_end: bool) -> dict[ast.Call, tuple[Guard, ...]]:
    """The sides of the `if`s each call in one function's source sits under, outermost first."""
    body = tree.body if isinstance(tree, ast.Module) else []
    name = next((node.name for node in body if isinstance(node, _SCOPES)), "")
    return dict(_Reader(name, returns_end).block(body, ()))


__all__ = ["Guard", "call_guards"]
