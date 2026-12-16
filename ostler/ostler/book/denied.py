"""From a state, every action the domain would turn away and the rule it breaks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from ostler.book.model import Model, Rule


@dataclass(frozen=True)
class Denial:
    action: object
    rule: Rule[Any, Any]

    def __str__(self) -> str:
        return f"you cannot {self.action}: {self.rule.message} ({self.rule.name}, {self.rule.status})"


def denied(model: Model, candidates: Iterable[object]) -> list[Denial]:
    out = []
    for action in candidates:
        rule = model.explain(action)
        if rule is not None:
            out.append(Denial(action, rule))
    return out
