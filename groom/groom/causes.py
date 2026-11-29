"""What stopped an interrupted run, in the words an operator reads."""

from __future__ import annotations

from typing import Any

CTRL_C = "ctrl-c"
STOP_COMMAND = "stop command"
SIGNAL_PREFIX = "SIG"


def words(cause: str) -> str:
    """The wording of a recorded interrupt cause, or an empty string for one that names nothing, such as the ``KeyboardInterrupt`` older runs recorded."""
    if cause == CTRL_C:
        return "Ctrl-C"
    if cause == STOP_COMMAND:
        return STOP_COMMAND
    if cause.startswith(SIGNAL_PREFIX) and cause.isalnum() and cause.isupper():
        return f"killed ({cause})"
    return ""


def label(ending: str, cause: str) -> str:
    """The ending word followed by the cause words when the ending is an interrupt that recorded one."""
    said = words(cause) if ending == "interrupted" else ""
    return f"{ending}: {said}" if said else ending


def recorded(attrs: dict[str, Any]) -> tuple[str, str, str]:
    """The error kind, error class and interrupt cause a root span recorded, each empty when absent."""
    return (str(attrs.get("error.kind") or ""), str(attrs.get("error.class") or ""), str(attrs.get("interrupt.cause") or ""))
