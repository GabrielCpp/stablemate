"""Rendering a repo's agent files from its prompt library, so a skill the library changed since the last render does not refuse a commit."""
from __future__ import annotations

from pathlib import Path

import yaml

from workhorse_workflows.kit.tools import run_tool

AGENTS_CONFIG = "agents.yml"


def selects_agents(root: Path) -> bool:
    """Whether *root*'s agents config turns on any harness in its `agents:` table, the selection farrier renders for."""
    config = root / AGENTS_CONFIG
    if not config.is_file():
        return False
    loaded = yaml.safe_load(config.read_text(encoding="utf-8"))
    table = loaded.get("agents") if isinstance(loaded, dict) else None
    return isinstance(table, dict) and any(bool(value) for value in table.values())


def render_agent_files_returning_failure(root: Path) -> str:
    """Render *root*'s agent files with farrier when the repo selects any. Returns why the render failed, and empty when it did not fail."""
    if not selects_agents(root):
        return ""
    try:
        result = run_tool(["farrier", "install", "--repo", str(root)], root)
    except OSError as unavailable:
        return f"farrier could not run: {unavailable}"
    if result.returncode != 0:
        return f"farrier could not render them: {(result.stderr or result.stdout).strip()}"
    return ""
