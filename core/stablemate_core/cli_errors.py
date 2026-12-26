"""Shared CLI error boundary: one error-printing and exit-code mechanism for every tool."""
from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorRoute:
    """One expected exception type mapped to its stderr message format and exit code."""

    exc_type: type[BaseException] | tuple[type[BaseException], ...]
    exit_code: int
    prefix: str = "error: "
    format_error: Callable[[BaseException], str] | None = None


def run_cli(
    fn: Callable[[], int],
    routes: Sequence[ErrorRoute] = (),
    *,
    interrupt_message: str | None = "stopped",
    on_unexpected: Callable[[Exception], tuple[str, int]] | None = None,
) -> int:
    """Run ``fn`` and map declared CLI errors to stderr lines and exit codes."""
    try:
        return fn()
    except KeyboardInterrupt:
        if interrupt_message:
            print(interrupt_message, file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
    except BaseException as exc:
        for route in routes:
            if isinstance(exc, route.exc_type):
                text = route.format_error(exc) if route.format_error else str(exc).rstrip()
                if text or route.prefix:
                    print(f"{route.prefix}{text}", file=sys.stderr)
                return route.exit_code
        if on_unexpected is not None and isinstance(exc, Exception):
            text, code = on_unexpected(exc)
            print(text, file=sys.stderr)
            return code
        raise
