"""The QA result-schema types, neutral of any one family that consumes them."""
from __future__ import annotations

from typing import Any, Literal

from workhorse.pyflow import dry_run

from workhorse_workflows.kit.result import Result as _Result

BLOCKED_STATUSES = frozenset({"blocked", "unfixable", "not_passed", "invalid"})


class QaBaseResult(_Result):
    """Neutral counterpart of `coder`'s `CoderResult` — see the module docstring."""

    @property
    def blocked(self) -> bool:
        """This node cannot finish and something outside it has to decide."""
        return str(getattr(self, "status", "")).strip().lower() in BLOCKED_STATUSES

    @property
    def actionable(self) -> list[Any]:
        """The findings a fixer could actually act on — possibly none."""
        found = getattr(self, "findings", [])
        return [f for f in found if getattr(f, "actionable", False)]


@dry_run(ready="unneeded")
class StackStatus(QaBaseResult):
    """`ensure_stack`'s account of the durable QA stack: up, adopted, undeclared, or broken."""

    ready: Literal["yes", "no", "unneeded"] = "no"
    app_pid: str = ""
    app_pgid: str = ""
    entry_url: str = ""
    failed_step: str = ""
    notes: str = ""
    owned_pgids: tuple[str, ...] = ()
    app_logs: tuple[str, ...] = ()


__all__ = ["BLOCKED_STATUSES", "QaBaseResult", "StackStatus"]
