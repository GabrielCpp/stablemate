"""Admit a copy only when the containers it needs fit beside the copies already running."""

from __future__ import annotations

import os
import time
from collections.abc import Callable

from ostler.environments.process import Runner, run_command

BUDGET_ENV = "OSTLER_ENV_CONTAINER_BUDGET"
DEFAULT_BUDGET = 80
ADMISSION_POLL = 10.0


def running_containers(runner: Runner = run_command) -> dict[str, int]:
    """How many containers each compose project runs now, by project name."""
    outcome = runner(["docker", "ps", "--format", '{{.Label "com.docker.compose.project"}}'], capture=True)
    counts: dict[str, int] = {}
    for project in (outcome.stdout.split() if outcome.returncode == 0 else ()):
        counts[project] = counts.get(project, 0) + 1
    return counts


def container_budget() -> int:
    """The containers this machine's docker VM holds at once, `$OSTLER_ENV_CONTAINER_BUDGET` or the default."""
    raw = os.environ.get(BUDGET_ENV, "")
    return int(raw) if raw.isdigit() and int(raw) > 0 else DEFAULT_BUDGET


def admit(project: str, services: int, *, wait_seconds: int, runner: Runner = run_command,
          sleep: Callable[[float], None] = time.sleep, monotonic: Callable[[], float] = time.monotonic) -> str:
    """Wait until *services* more containers fit beside the other copies, and say who still holds the room when the wait ran out. The first copy is always admitted."""
    deadline = monotonic() + wait_seconds
    while True:
        others = {name: count for name, count in running_containers(runner).items() if name != project}
        if not others or sum(others.values()) + services <= container_budget():
            return ""
        if monotonic() >= deadline:
            held = ", ".join(f"{name} ({count})" for name, count in sorted(others.items()))
            return (f"{project} needs {services} containers and the budget is {container_budget()} "
                    f"(${BUDGET_ENV}); still held by {held}")
        sleep(ADMISSION_POLL)
