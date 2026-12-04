"""Reading `--params-file` (container boundary env) into the starting parameter map."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from workhorse.pyflow.registry import Registry

ENGINE_FLAGS_TAKING_VALUE = frozenset({
    "--runs-dir",
    "--run-id",
    "--params-file",
    "--cli",
    "--profile",
    "--config",
    "--workspace",
    "--repo-dir",
    "--worktree-branch",
    "--worktree-base",
    "--resume-run",
})


def selected_flow_name(argv: list[str], registry: Registry) -> str | None:
    """The sub-flow name in `argv` (after `run`), if the first positional names a registered flow."""
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--":
            break
        if token.startswith("-"):
            flag = token.split("=", 1)[0]
            index += 2 if ("=" not in token and flag in ENGINE_FLAGS_TAKING_VALUE) else 1
            continue
        return token if token in registry.flows else None
    return None


def load_params_file(file: str | None) -> dict[str, Any]:
    """Read a JSON object of workflow params from `--params-file`, or return `{}`."""
    if file is None:
        return {}
    try:
        raw = Path(file).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot read --params-file {file}: {exc}", file=sys.stderr)
        sys.exit(1)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: --params-file is not valid JSON: {exc}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(parsed, dict):
        print(
            "error: --params-file must be a JSON object (key→value map)", file=sys.stderr
        )
        sys.exit(1)
    return parsed
