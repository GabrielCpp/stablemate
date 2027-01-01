"""The attendant's own transcript root, and the reader that turns one into prose."""

from __future__ import annotations

import json
import logging
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from workhorse.runner import transcript as capture

from groom import turns

logger = logging.getLogger(__name__)

ATTEND_DIR = "attend"

MAX_SESSION_BYTES = turns.MAX_RECORD_BYTES

MAX_DETAIL_CHARS = 4000

_RESUME_TEMPLATES: dict[str, str] = {
    "claude": "claude --resume {sid}",
    "codex": "codex resume {sid}",
    "antigravity": "antigravity --conversation {sid}",
    "copilot": "copilot --session-id {sid}",
    "opencode": "opencode --session {sid}",
    "pi": "pi --session-id {sid}",
}


def resume_command(cli: str, session_id: str, workspace: str = "") -> str:
    """Interactive command to resume ``session_id`` on ``cli``, prefixed with ``cd`` when ``workspace`` is set."""
    if not session_id:
        return ""
    harness = Path(cli).name.strip().lower() if cli else "claude"
    template = _RESUME_TEMPLATES.get(harness, f"{shlex.quote(harness)} --resume {{sid}}")
    cmd = template.format(sid=shlex.quote(session_id))
    return f"cd {shlex.quote(workspace)} && {cmd}" if workspace else cmd


def attend_root() -> Path:
    """``<groom data dir>/transcripts/attend`` — the sibling of the run-major tree."""
    return turns.transcripts_root() / ATTEND_DIR


def session_dir(session_id: str) -> Path:
    return attend_root() / session_id


def copy_session(session_id: str, cli: str = "") -> int:
    """Copy or export this session out of the CLI's store into groom's; bytes written."""
    if not session_id:
        return 0
    harness = Path(cli).name.strip().lower() if cli else ""
    try:
        sources = capture.store_files(harness, session_id) if harness else capture.probe_stores(session_id)[1]
    except (OSError, ValueError):
        logger.warning("attend: could not resolve the store for %s", session_id)
        sources = []

    target = session_dir(session_id)
    if sources:
        try:
            target.mkdir(parents=True, exist_ok=True)
            for source in sources:
                if source.is_dir():
                    dest = target / source.name
                    shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(source, dest, dirs_exist_ok=True)
                else:
                    shutil.copyfile(source, target / source.name)
            return sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
        except OSError as exc:
            logger.warning("attend: transcript copy for %s incomplete: %s", session_id, exc)
            return 0

    try:
        exported = (
            capture.export_session(harness, session_id)
            if harness
            else capture.probe_exporters(session_id)[1]
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("attend: could not export transcript for %s", session_id)
        exported = None
    if not exported:
        return 0
    try:
        target.mkdir(parents=True, exist_ok=True)
        dest = target / f"{session_id}.export.json"
        dest.write_bytes(exported)
        return dest.stat().st_size
    except OSError as exc:
        logger.warning("attend: transcript export write for %s failed: %s", session_id, exc)
        return 0


def has_body(session_id: str) -> bool:
    directory = session_dir(session_id)
    return bool(session_id) and directory.is_dir() and (
        any(directory.rglob("*.jsonl")) or any(directory.rglob("*.json"))
    )


def ensure_body(session_id: str, cli: str = "") -> bool:
    """Copy on first read when the exit-time copy did not happen (or groom was killed)."""
    if has_body(session_id):
        return True
    copy_session(session_id, cli=cli)
    return has_body(session_id)




def _text_of(content: Any) -> str:
    """Every text block in a message body, joined."""
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or "").strip())
    return "\n\n".join(part for part in parts if part).strip()


SUMMARY_KEYS = (
    "file_path", "filePath", "path", "command", "pattern", "query", "url", "description", "prompt",
    "Path", "CommandLine", "Pattern", "Query", "Url",
)

SESSION_TYPES = ("user", "assistant")


def tool_subject(args: Any) -> str:
    """What the call was *about* — the path, the command, the pattern — as one line."""
    if isinstance(args, dict):
        for key in SUMMARY_KEYS:
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip().splitlines()[0][:160]
    return ""


def session_message(record: dict[str, Any]) -> dict[str, Any] | None:
    """The message of a Claude Code transcript line, or None for a line that is not a session line.

    Claude Code also writes the API requests it sent and its attachments into the same file, and the ones that carry a ``message`` are not part of the conversation.
    """
    if record.get("type", SESSION_TYPES[0]) not in SESSION_TYPES:
        return None
    message = record.get("message")
    return message if isinstance(message, dict) else None


def _tool_summary(name: str, args: Any) -> str:
    subject = tool_subject(args)
    return f"{name}: {subject}" if subject else name


def _detail_of(args: Any) -> str:
    """The call's arguments as prose, one ``key: value`` per line — never raw JSON."""
    if isinstance(args, str):
        return args[:MAX_DETAIL_CHARS]
    if not isinstance(args, dict):
        return ""
    lines: list[str] = []
    for key, value in args.items():
        rendered = value if isinstance(value, str) else json.dumps(value, default=str)
        lines.append(f"{key}: {rendered}")
    return "\n".join(lines)[:MAX_DETAIL_CHARS]


def _result_text(content: Any, limit: int | None = MAX_DETAIL_CHARS) -> str:
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "\n".join(
            str(block.get("text") or "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    else:
        return ""
    return text[:limit]


def _entries(path: Path, sidechain: bool = False) -> list[dict[str, Any]]:
    """One transcript file as an ordered list of rendered entries."""
    entries: list[dict[str, Any]] = []
    pending: dict[str, dict[str, Any]] = {}
    try:
        raw = path.read_text(errors="replace")
    except OSError:
        return entries

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        message = session_message(record)
        if message is None:
            continue
        role = str(message.get("role") or record.get("type") or "")
        content = message.get("content")

        results = [
            block
            for block in (content if isinstance(content, list) else [])
            if isinstance(block, dict) and block.get("type") == "tool_result"
        ]
        for block in results:
            call = pending.pop(str(block.get("tool_use_id") or ""), None)
            text = _result_text(block.get("content"))
            if call is not None:
                call["result"] = text
                call["failed"] = bool(block.get("is_error"))
            elif text:
                entries.append({"kind": "tool", "name": "result", "summary": "result",
                                "detail": "", "result": text, "failed":
                                bool(block.get("is_error")), "sidechain": sidechain})
        if results:
            continue

        text = _text_of(content)
        if text:
            entries.append({"kind": "message", "role": role, "text": text,
                            "sidechain": sidechain})

        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = str(block.get("name") or "tool")
            args = block.get("input")
            call = {
                "kind": "tool",
                "name": name,
                "summary": _tool_summary(name, args),
                "detail": _detail_of(args),
                "result": "",
                "failed": False,
                "sidechain": sidechain,
            }
            entries.append(call)
            use_id = str(block.get("id") or "")
            if use_id:
                pending[use_id] = call

    return entries


def _parse_any_jsonl(path: Path) -> list[dict[str, Any]]:
    """Render one JSONL transcript from any supported harness."""
    entries = _entries(path)
    if entries:
        return entries
    from groom import transcript_parse

    parsed = transcript_parse.read_files({"transcript.jsonl": path})
    if parsed:
        return [{**entry, "sidechain": bool(entry.get("sidechain", False))} for entry in parsed]
    return []


def render_session(session_id: str) -> dict[str, Any]:
    """The whole session as a conversation, subagent sidechains folded in after it."""
    directory = session_dir(session_id)
    main = directory / f"{session_id}.jsonl"
    entries: list[dict[str, Any]] = []
    if main.is_file():
        entries.extend(_parse_any_jsonl(main))
    elif directory.is_dir():
        jsonl_files = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".jsonl")
        if jsonl_files:
            for path in jsonl_files:
                entries.extend(_parse_any_jsonl(path))
        else:
            json_files = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".json")
            if json_files:
                from groom import transcript_parse

                for path in json_files:
                    parsed = transcript_parse.read_files({"transcript.json": path})
                    if parsed:
                        entries.extend({**entry, "sidechain": False} for entry in parsed)
    sidechains = directory / session_id
    if sidechains.is_dir():
        for path in sorted(sidechains.rglob("*.jsonl")):
            found = _entries(path, sidechain=True)
            if found:
                entries.append({"kind": "divider", "label": f"subagent · {path.stem}"})
                entries.extend(found)
    return {
        "session_id": session_id,
        "present": bool(entries),
        "path": str(directory),
        "entries": entries,
    }
