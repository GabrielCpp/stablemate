"""A story's status and the operator's answer file."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse import gates
from workhorse_workflows.coder.shared.schemas.dev import (
    OperatorAnswer,
)

ANSWERED = "ANSWERED"
CONSUMED = "CONSUMED"




def read_gate(logger: logging.Logger, gate: Path) -> OperatorAnswer:
    """Take the operator's answer off the gate file at `gate` and consume it."""
    if not gate.exists():
        logger.warning("no operator context at %s — treating the block as unanswered", gate)
        return OperatorAnswer()

    content = gate.read_text(encoding="utf-8")
    if gates.status_of(content) == ANSWERED:
        gate.write_text(gates.set_status(content, CONSUMED), encoding="utf-8")
        logger.info("consumed the operator's answer in %s", gate)

    scope = "epic" if gates.scope_of(content) == "epic" else "story"
    return OperatorAnswer(answered=True, scope=scope, content=content)


__all__ = ["read_gate"]
