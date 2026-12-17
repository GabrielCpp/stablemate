#!/usr/bin/env python3
"""Guard two failure modes around workhorse runs: manual log polling and forgetting to re-arm await_update."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

RUN_POLL_PATTERN = re.compile(
    r"(?:\b(?:tail|watch)\b[^\n]*\.agents/runs/)"
    r"|(?:\bwhile\b[^\n]*\.agents/runs/)"
    r"|(?:\bgrep\b[^\n]*\.agents/runs/[^\s]*/(?:launch|resume)\.log)",
    re.IGNORECASE,
)


def _state_dir() -> Path:
    return Path.home() / ".cache" / "groom" / "watches"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _cwd_matches(watch_cwd: str, hook_cwd: str) -> bool:
    if not hook_cwd or not watch_cwd:
        return True
    try:
        w = Path(watch_cwd).resolve()
        h = Path(hook_cwd).resolve()
    except OSError:
        return watch_cwd == hook_cwd
    return w == h or w in h.parents or h in w.parents


def _check_pre_tool(event: dict[str, Any]) -> dict[str, Any]:
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return {}
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        return {}
    if RUN_POLL_PATTERN.search(command):
        return {
            "decision": "deny",
            "reason": (
                "Do not tail or poll `.agents/runs/` logs directly. "
                "Use the groom MCP `watch` and `await_update` tools (or `groom status --run <id>`) instead."
            ),
        }
    return {}


def active_unawaited_runs(directory: Path, hook_cwd: str) -> list[str]:
    if not directory.is_dir():
        return []
    missing: list[str] = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        pid = data.get("pid")
        if isinstance(pid, int) and not _pid_alive(pid):
            try:
                path.unlink()
            except OSError:
                pass
            continue
        if data.get("push_channel") is True:
            continue
        if int(data.get("in_flight") or 0) > 0:
            continue
        if not _cwd_matches(str(data.get("cwd") or ""), hook_cwd):
            continue
        runs = data.get("runs")
        if not isinstance(runs, dict):
            continue
        for run_id, info in runs.items():
            if isinstance(info, dict) and info.get("ended") is not True:
                missing.append(str(run_id))
    return sorted(dict.fromkeys(missing))


def _check_stop(event: dict[str, Any], directory: Path | None = None) -> dict[str, Any]:
    if event.get("stop_hook_active"):
        return {}
    hook_cwd = str(event.get("cwd") or "")
    missing = active_unawaited_runs(directory or _state_dir(), hook_cwd)
    if not missing:
        return {}
    joined = ", ".join(missing)
    return {
        "decision": "block",
        "reason": (
            f"Watched run(s) still active with no await_update running: {joined}. "
            "Call groom `await_update` to keep receiving updates, or call `watch` with `stop: true` if you are done watching."
        ),
    }


def main(argv: list[str]) -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    if not isinstance(event, dict):
        return 0
    mode = argv[1] if len(argv) > 1 else ""
    out = _check_pre_tool(event) if mode == "--pre-tool" else _check_stop(event) if mode == "--stop" else {}
    if out:
        sys.stdout.write(json.dumps(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
