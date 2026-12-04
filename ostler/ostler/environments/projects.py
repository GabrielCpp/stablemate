"""What docker says of the compose projects that run now."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass

from ostler.environments.process import Runner, run_command


@dataclass(frozen=True)
class ProjectStates:
    """What `docker compose ls` said of every compose project, or why it said nothing."""

    projects: Mapping[str, str]
    error: str = ""

    def of(self, project: str) -> str:
        """`running` when any container of the project runs, `stopped` when none does, `unknown` when docker could not say."""
        return "unknown" if self.error else ("running" if "running(" in self.projects.get(project, "") else "stopped")

    def running(self, project: str) -> bool:
        return self.of(project) == "running"


def project_states(runner: Runner = run_command) -> ProjectStates:
    """Ask docker once which compose projects have a running container. A status line such as `exited(3), running(7)` is running."""
    try:
        outcome = runner(["docker", "compose", "ls", "--all", "--format", "json"], capture=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return ProjectStates({}, f"docker compose ls failed: {exc}")
    if outcome.returncode != 0:
        detail = (outcome.stderr or "").strip()
        return ProjectStates({}, f"docker compose ls exited {outcome.returncode}" + (f": {detail}" if detail else ""))
    try:
        rows = json.loads(outcome.stdout or "[]")
    except json.JSONDecodeError:
        return ProjectStates({}, "docker compose ls printed no JSON")
    if not isinstance(rows, list):
        return ProjectStates({}, "docker compose ls printed no list")
    return ProjectStates({str(row.get("Name", "")): str(row.get("Status", "")) for row in rows
                          if isinstance(row, dict)})
