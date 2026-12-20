"""The batched bridge script Antigravity runs for guard hooks, and where it installs."""

from __future__ import annotations

import json
import shlex
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from farrier.antigravity_bridge_script import ANTIGRAVITY_SCRIPT_TEMPLATE
from farrier.renderer import Rendered

ANTIGRAVITY_GUARDS = ".gemini/config/hooks.json"
ANTIGRAVITY_BRIDGE = ".gemini/config/hooks/farrier-guards.py"
ANTIGRAVITY_HOOK = "farrier-guards"
ANTIGRAVITY_EVENTS = {
    "tool": "PreToolUse",
    "after": "PostToolUse",
    "done": "Stop",
    "invoke": "PreInvocation",
}
ANTIGRAVITY_TOOLS = {
    "shell": "run_command",
    "edit": "edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content",
    "read": "read_file|view_file",
    "search": "grep_search|find_by_name",
    "mcp": "call_mcp_tool|mcp_.*",
}
ANTIGRAVITY_NAMES = {
    "run_command": "Bash",
    "view_file": "Read",
    "read_file": "Read",
    "write_file": "Write",
    "edit_file": "Edit",
    "write_to_file": "Write",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "Edit",
    "grep_search": "Grep",
    "find_by_name": "Glob",
}


class GuardLike(Protocol):
    @property
    def when(self) -> str: ...
    @property
    def timeout(self) -> int | None: ...


def _union_matcher(entries: Sequence[dict[str, str]]) -> str:
    tokens: list[str] = []
    for entry in entries:
        for part in entry["matcher"].split("|"):
            if part and part not in tokens:
                tokens.append(part)
    return "|".join(tokens)


def render_antigravity_bridge(table: dict[str, list[dict[str, str]]]) -> str:
    names = "\n".join(f'    "{key}": "{value}",' for key, value in ANTIGRAVITY_NAMES.items())
    return ANTIGRAVITY_SCRIPT_TEMPLATE.replace("@@NAMES@@", names).replace(
        "@@GUARDS@@", json.dumps(table, indent=2, ensure_ascii=False)
    )


def antigravity_guard_files[G: GuardLike](
    guards: Sequence[G],
    home: Path,
    *,
    command_for: Callable[[G], str],
    matcher_for: Callable[[G], str],
    default_timeout: int,
) -> dict[Path, Rendered]:
    """Antigravity's batched hooks.json and bridge script with embedded guard entries."""
    bridge = shlex.quote(str(home / ANTIGRAVITY_BRIDGE))
    table: dict[str, list[dict[str, str]]] = {moment: [] for moment in ANTIGRAVITY_EVENTS}
    timeouts: dict[str, int] = {}
    for guard in guards:
        moment = guard.when if guard.when in ANTIGRAVITY_EVENTS else "tool"
        entry: dict[str, str] = {"command": command_for(guard)}
        if moment in ("tool", "after"):
            entry["matcher"] = matcher_for(guard)
        table[moment].append(entry)
        timeout = guard.timeout or default_timeout
        timeouts[moment] = max(timeouts.get(moment, 0), timeout)
    hooks: dict[str, list[dict[str, Any]]] = {}
    for moment, event in ANTIGRAVITY_EVENTS.items():
        entries = table[moment]
        if not entries:
            continue
        handler: dict[str, Any] = {
            "type": "command",
            "command": f"python3 {bridge} {moment}",
            "timeout": timeouts[moment],
        }
        if moment in ("tool", "after"):
            hooks[event] = [{"matcher": _union_matcher(entries), "hooks": [handler]}]
        else:
            hooks[event] = [handler]
    document = json.dumps({ANTIGRAVITY_HOOK: hooks}, indent=2, ensure_ascii=False) + "\n"
    return {
        home / ANTIGRAVITY_GUARDS: Rendered(document, verbatim=True, assumed=True),
        home / ANTIGRAVITY_BRIDGE: Rendered(render_antigravity_bridge(table), verbatim=True),
    }
