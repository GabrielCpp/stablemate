"""What every fresh review turn shares: one session of its own, capped in time."""
from __future__ import annotations

from typing import Any

from workhorse.pyflow import Workflow

from workhorse_workflows.coder.review.nodes import resolve_review_target
from workhorse_workflows.coder.shared.owner import SILENCE_S, owner_profile, turn_seconds


REASON_CHARS = 200


def reason(exc: BaseException) -> str:
    """Why a turn ended without a reply, on one line."""
    return " ".join(str(exc).split())[:REASON_CHARS].rstrip(".") or type(exc).__name__


def options(flow: Workflow, key: str, power: str, review_minutes: int) -> dict[str, Any]:
    """The options of one fresh, capped turn on session chain `key`."""
    flow.reset_session(key)
    unbounded = review_minutes == 0
    allowance = turn_seconds(review_minutes)
    return {
        "power": power,
        "timeout": float("inf") if unbounded else allowance,
        "deadline": None if unbounded else allowance,
        "silence": SILENCE_S,
        "profile": owner_profile("review"),
        "session": key,
        "add_dirs": list(flow.ctx.dirs),
    }


def args(flow: Workflow, **extra: Any) -> dict[str, Any]:
    """What every review prompt reads about the change, with the turn's own values."""
    target = flow.output(resolve_review_target)
    return {
        "repos": [r.model_dump() for r in target.repos],
        "has_story": bool(target.story_id),
        "story_path": target.story_path,
        "spec_dir": target.spec_dir,
        **extra,
    }


__all__ = ["args", "options", "reason"]
