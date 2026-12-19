"""The script Antigravity runs for each guard hook, and where it installs."""

from __future__ import annotations

from farrier.guard_bridge import render_bridge

ANTIGRAVITY_GUARDS = ".gemini/config/hooks.json"
ANTIGRAVITY_BRIDGE = ".gemini/config/hooks/farrier-guards.py"
ANTIGRAVITY_HOOK = "farrier-guards"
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
ANTIGRAVITY_CLAUDE_INPUT = """
def pick(args, *keys):
    folded = {str(key).lower(): value for key, value in args.items()}
    return next((folded[key.lower()] for key in keys if key.lower() in folded), None)


def edit_items(args):
    found = pick(args, "Edits", "ReplacementChunks", "Chunks")
    if isinstance(found, list):
        return [item for item in found if isinstance(item, dict)]
    return []


def edit_pair(item):
    return {
        "old_string": pick(item, "Target", "TargetContent", "OldString"),
        "new_string": pick(item, "Replacement", "ReplacementContent", "NewString"),
    }


def claude_input(name, args):
    if name == "Bash":
        out = {"command": pick(args, "CommandLine", "Command")}
        if pick(args, "IsDaemon") is True:
            out["run_in_background"] = True
        return out
    path = pick(args, "AbsolutePath", "TargetFile", "Path", "FilePath", "File")
    if name == "Read":
        return {"file_path": path}
    if name in ("Grep", "Glob"):
        return {
            "pattern": pick(args, "Query", "Pattern"),
            "path": pick(args, "SearchPath", "SearchDirectory", "Path", "Directory"),
        }
    if name == "Write":
        return {"file_path": path, "content": pick(args, "CodeContent", "Content")}
    if name == "MultiEdit":
        return {"file_path": path, "edits": [edit_pair(item) for item in edit_items(args)]}
    if name == "Edit":
        items = edit_items(args)
        chunk = items[0] if items else args
        return {"file_path": path, **edit_pair(chunk)}
    return dict(args)
"""
ANTIGRAVITY_ARGS = """
    call = event.get("toolCall")
    if not isinstance(call, dict):
        call = {}
    raw = call.get("name") or ""
    session = event.get("conversationId")
    args = call.get("args")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    if raw == "call_mcp_tool":
        server = pick(args, "ServerName")
        tool_name = pick(args, "ToolName")
        if isinstance(server, str) and server and isinstance(tool_name, str) and tool_name:
            raw = f"mcp__{server}__{tool_name}"
        mcp_args = pick(args, "Arguments")
        args = mcp_args if isinstance(mcp_args, dict) else {}
    elif raw.startswith("mcp_") and not raw.startswith("mcp__"):
        parts = raw.split("_", 2)
        if len(parts) == 3 and parts[1] and parts[2]:
            raw = f"mcp__{parts[1]}__{parts[2]}"
    elif raw == "write_file" and pick(args, "Append") is True:
        raw = "edit_file"
        args = {
            "Path": pick(args, "AbsolutePath", "TargetFile", "Path", "FilePath", "File"),
            "Target": "",
            "Replacement": pick(args, "CodeContent", "Content") or "",
        }
    elif NAMES.get(raw) == "Edit" and len(edit_items(args)) > 1:
        raw = "MultiEdit"
"""
ANTIGRAVITY_VERDICT = """
    if decision.get("permissionDecision") == "deny":
        return deny(decision.get("permissionDecisionReason") or DENIED)
    if decision.get("decision") in ("deny", "block"):
        return deny(decision.get("reason") or DENIED)
    updated = decision.get("updatedInput")
    if (
        name == "Bash"
        and decision.get("permissionDecision") == "allow"
        and isinstance(updated, dict)
        and isinstance(updated.get("command"), str)
    ):
        return {"decision": "allow", "overwrite": {"CommandLine": updated["command"]}}
"""
ANTIGRAVITY_STOP = """
    session = event.get("conversationId")
    reason_code = event.get("terminationReason")
    aborted = isinstance(reason_code, str) and reason_code not in ("", "NO_TOOL_CALL")
    active = aborted or bool(event.get("continuationActive")) or continued(event).exists()
    extra_stop = {"aborted": aborted, "fully_idle": event.get("fullyIdle")}
"""
ANTIGRAVITY_CONTINUED = """
def continued(event):
    turn = f"{event.get('conversationId')}\\n{event.get('lastUserInput')}"
    digest = hashlib.sha256(turn.encode("utf-8")).hexdigest()[:24]
    return Path(tempfile.gettempdir()) / "farrier-agy-stop" / digest
"""
ANTIGRAVITY_KEEP_GOING = """
    marker = continued(event)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        pass
    return {"decision": "continue", "reason": reason}
"""
ANTIGRAVITY_BRIDGE_TEXT = render_bridge(
    ANTIGRAVITY_NAMES,
    ANTIGRAVITY_CLAUDE_INPUT + ANTIGRAVITY_CONTINUED,
    ANTIGRAVITY_ARGS,
    '{"decision": "deny", "reason": reason}',
    ANTIGRAVITY_VERDICT,
    ANTIGRAVITY_STOP,
    ANTIGRAVITY_KEEP_GOING,
)
