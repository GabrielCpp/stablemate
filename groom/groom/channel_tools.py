from __future__ import annotations

from typing import Any

DEFAULT_EVERY_MIN = 30.0
DEFAULT_AWAIT_S = 3600.0
MAX_AWAIT_S = 7200.0
SEARCH_ROOTS = "books,pages,manuals,systems,docs,milestones"
SEARCH_LIMIT = 8
SEARCH_LIMIT_MAX = 20

INSTRUCTIONS = (
    "groom carries workhorse runs to this session and this session's answers back to them. "
    "Call the watch tool with a run_id to follow a run over its persistent /feed WebSocket. "
    "In Claude Code with --dangerously-load-development-channels, updates arrive automatically as "
    '<channel source="groom" run_id="..." kind="...">. '
    "In Antigravity and every other harness, call await_update after watch (and re-arm await_update after handling "
    "each update) to receive buffered and live updates without losing frames between turns. "
    "kind=event is an attention event the moment it fires: blocked, ended, stuck, stalled, gave-up, churn, "
    "watchdog, died, waiting or compact-loop. The event attribute names it. A blocked event is a question from the run's outbox: "
    "its gate_path attribute names the gate, and the reply tool with that gate_path answers it. "
    "kind=inbox is a message the run left for its operator, such as a failure handoff (inbox_kind=failure), or the "
    "run's reply to a message this session sent (in_reply_to names it). "
    "kind=digest is the periodic summary of the run, sent even when nothing happened. "
    "kind=connection reports that groom became unreachable or came back. After a loss the watch replays what it "
    "missed. The reply tool without gate_path leaves a message in the run's inbox, which the run reads at its "
    "next poll point."
)

WATCH_TOOL: dict[str, Any] = {
    "name": "watch",
    "description": (
        "Follow a workhorse run over its persistent /feed WebSocket: each attention event as it fires, each "
        "message the run leaves for its operator, and a digest on an interval. Reconnects and replays missed "
        "frames automatically. Call again with stop=true to end the watch."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "run_id": {"type": "string", "description": "Exact run_id to follow."},
            "every_minutes": {
                "type": "number",
                "description": f"Digest interval in minutes, at least 1 (default {DEFAULT_EVERY_MIN:g}).",
            },
            "stop": {"type": "boolean", "description": "End the watch on this run instead of starting one."},
        },
        "required": ["run_id"],
    },
}

AWAIT_UPDATE_TOOL: dict[str, Any] = {
    "name": "await_update",
    "description": (
        "Return queued updates from watched runs immediately, or block until the next event, inbox message, "
        "digest or connection notice arrives. Keeps the underlying WebSocket open so no updates are lost "
        "between calls. Re-call after handling each wake until the run ends or watch(stop=true) is called."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "run_id": {
                "type": "string",
                "description": "Optional run_id to wait on. Omit to receive the next update from any watched run.",
            },
            "timeout_seconds": {
                "type": "number",
                "description": f"Maximum seconds to wait before returning (default {DEFAULT_AWAIT_S:g}, max {MAX_AWAIT_S:g}).",
            },
        },
        "required": [],
    },
}

REPLY_TOOL: dict[str, Any] = {
    "name": "reply",
    "description": (
        "Send text to a workhorse run. With gate_path it answers that operator gate, and the parked run resumes. "
        "Without gate_path it leaves a message in the run's inbox."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "run_id": {"type": "string", "description": "Exact run_id to send to."},
            "text": {"type": "string", "description": "The answer or the message."},
            "gate_path": {
                "type": "string",
                "description": "The gate_path of the blocked event being answered. Omit it to leave an inbox message.",
            },
        },
        "required": ["run_id", "text"],
    },
}

SEARCH_TOOL: dict[str, Any] = {
    "name": "search",
    "description": (
        "Deprecated alias for `ostler mcp`'s search tool. Search the product knowledge: the manuals' use "
        "cases with whether the app keeps each, the service books, the system, product, team and company pages, "
        "the constitution and the design system, and the milestones."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "q": {"type": "string", "description": "The words to search for."},
            "kind": {"type": "string", "description": "Keep one kind of hit, such as rule, journey or decision."},
            "root": {
                "type": "string",
                "description": f"Comma list of roots to read (default {SEARCH_ROOTS}).",
            },
            "service": {"type": "string", "description": "Keep only the book of this service."},
            "limit": {
                "type": "integer",
                "description": f"Most hits to return (default {SEARCH_LIMIT}, at most {SEARCH_LIMIT_MAX}).",
            },
        },
        "required": ["q"],
    },
}
