"""The `device:` steps of a book's stack: their schema and how a stack file's list of them is read."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

DEVICE: dict[str, Any] = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "run": {"type": "string"},
                       "working-directory": {"type": "string"},
                       "timeout": {"type": "integer", "minimum": 1}},
        "required": ["name", "run"],
        "additionalProperties": False,
    },
}
DEVICE_KEYS = frozenset(DEVICE["items"]["properties"])


def read_device(errors: list[str], where: str, raw: object) -> tuple[dict[str, Any], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        errors.append(f"{where}: `device:` is not a list of steps")
        return ()
    steps: list[dict[str, Any]] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            errors.append(f"{where}: device step {index} is not a mapping")
            continue
        step: dict[str, Any] = {str(key): value for key, value in item.items()}
        label = step.get("name") if isinstance(step.get("name"), str) else str(index)
        problems = [f"`{key}` is not a device key ({_listing(DEVICE_KEYS)})"
                    for key in sorted(str(key) for key in step) if key not in DEVICE_KEYS]
        problems += [f"`{key}` is not a string" for key in ("name", "run")
                     if not isinstance(step.get(key), str)]
        if "working-directory" in step and not isinstance(step["working-directory"], str):
            problems.append("`working-directory` is not a string")
        timeout = step.get("timeout")
        if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, int)
                                    or timeout < 1):
            problems.append("`timeout` is not a positive number of seconds")
        for problem in problems:
            errors.append(f"{where}: device step `{label}`: {problem}")
        if not problems:
            steps.append(step)
    return tuple(steps)


def _listing(keys: Iterable[str]) -> str:
    return ", ".join(f"`{key}`" for key in sorted(keys))
