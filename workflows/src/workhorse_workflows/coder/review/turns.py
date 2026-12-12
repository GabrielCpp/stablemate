"""What every fresh review turn shares: one session of its own, capped in time."""
from __future__ import annotations

from typing import Any

from workhorse.pyflow import Workflow

from workhorse_workflows.coder.role.turn_limit import SILENCE_S, owner_profile, turn_seconds

REASON_CHARS = 200


def reason(exc: BaseException) -> str:
    """Why a turn ended without a reply, on one line."""
    return " ".join(str(exc).split())[:REASON_CHARS].rstrip(".") or type(exc).__name__


def options(flow: Workflow, key: str, turn_minutes: int) -> dict[str, Any]:
    """The options of one fresh, capped turn on session chain `key`."""
    flow.reset_session(key)
    allowance = turn_seconds(turn_minutes)
    return {
        "power": "high",
        "timeout": allowance,
        "deadline": allowance,
        "silence": SILENCE_S,
        "profile": owner_profile("review"),
        "session": key,
        "add_dirs": list(flow.ctx.dirs),
    }


__all__ = ["options", "reason"]
