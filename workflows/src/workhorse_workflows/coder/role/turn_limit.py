"""The budgets and bounds every lane's owner turn runs under."""
from __future__ import annotations

from typing import Any

from workhorse.pyflow import AgentTimeout
from workhorse.runner.backends import AgentProfile

TURN_MINUTES = 180

SILENCE_S = 1800.0

COMMAND_CAP_S = 1500

SHORT_COMMAND_CAP_S = 120

SHORT_COMMAND_LANES = frozenset({"dev", "review", "spec", "qa"})

HUMAN_MODES = frozenset({"human", "operator"})

CUT_CONTINUE_NOTE = (
    "Your last turn was cut at its time allowance. Your session is kept. "
    "Finish only what remains of this phase, commit, and hand off. "
    "Do not widen the scope."
)


def turn_seconds(minutes: int) -> float:
    """The wall-clock allowance of one owner turn, in seconds, from its `turn_minutes`."""
    return minutes * 60.0


def _span(seconds: float) -> str:
    """A turn limit as the operator reads it: `3 h` for whole hours, else minutes."""
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60} h" if minutes % 60 == 0 else f"{minutes} min"


def cut_notes(turn: str, exc: AgentTimeout) -> str:
    """What the operator reads when a turn was cut: the time limit that ran out, or the silence that spent its retries."""
    if exc.deadline_s is not None:
        return (
            f"{turn} ran out of its {_span(exc.deadline_s)} and was cut.\n\n"
            "Its session is kept. Answer here and the turn starts again on the same session, "
            "with your answer in hand."
        )
    return (
        f"{turn} went quiet, was cut, and its retries are spent: {exc}\n\n"
        "Answer here and the turn starts again, with your answer in hand."
    )


def owner_options(session: str, turn_s: float, dirs: list[str], lane: str = "qa") -> dict[str, Any]:
    """What every owner turn is given besides its prompt, contract and arguments."""
    return {
        "power": "high",
        "timeout": turn_s,
        "deadline": turn_s,
        "silence": SILENCE_S,
        "profile": owner_profile(lane),
        "session": session,
        "add_dirs": dirs,
    }


def owner_profile(lane: str) -> AgentProfile:
    """The agent profile of one lane's owner, with the short command cap where the run does the long checks after the turn."""
    cap = SHORT_COMMAND_CAP_S if lane in SHORT_COMMAND_LANES else COMMAND_CAP_S
    return AgentProfile(name=f"coder-{lane}", command_timeout_s=cap)


__all__ = [
    "CUT_CONTINUE_NOTE",
    "COMMAND_CAP_S",
    "HUMAN_MODES",
    "SHORT_COMMAND_CAP_S",
    "SILENCE_S",
    "TURN_MINUTES",
    "cut_notes",
    "owner_profile",
    "turn_seconds",
]
