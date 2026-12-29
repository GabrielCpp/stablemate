"""Strict fail-on-skip mode for book journey runs (`OSTLER_BOOK_FAIL_ON_SKIP=1`)."""

from __future__ import annotations

import os

from ostler.book.journey import JourneyResult, StepResult

FAIL_ON_SKIP_ENV = "OSTLER_BOOK_FAIL_ON_SKIP"
_TRUTHY = frozenset({"1", "true", "yes", "on"})


def fail_on_skip_enabled(explicit: bool | None = None) -> bool:
    """Whether skipped or `CannotArrange` steps must fail the journey (`ok=False`)."""
    if explicit is not None:
        return explicit
    return os.environ.get(FAIL_ON_SKIP_ENV, "").strip().lower() in _TRUTHY


def cannot_arrange_step(
    step: object,
    rows: tuple[object, ...],
    reason: str,
    *,
    text: str = "",
    fail_on_skip: bool | None = None,
) -> StepResult:
    """Build the `StepResult` for a `CannotArrange` or blocked step; fails hard when strict mode is active."""
    if fail_on_skip_enabled(fail_on_skip):
        return StepResult(
            step, None, None, rows, (), False, f"cannot arrange (fail-on-skip): {reason}", text=text, skipped=""
        )
    return StepResult(step, None, None, rows, (), True, f"skipped: {reason}", text=text, skipped=reason)


def enforce_result(result: JourneyResult, *, fail_on_skip: bool | None = None) -> JourneyResult:
    """Convert any skipped steps on *result* into hard failures when strict fail-on-skip mode is active."""
    if not fail_on_skip_enabled(fail_on_skip):
        return result
    for step in result.steps:
        if step.skipped:
            reason = step.skipped
            step.ok = False
            step.skipped = ""
            step.note = f"skipped (fail-on-skip): {reason}"
    return result
