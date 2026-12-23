"""``ostler mcp``: a stdio MCP server exposing read-only business-knowledge search over books, pages and milestones."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterable
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from ostler import index as index_mod, layout as layout_mod
from ostler._vendor.stablemate_core.config import ConfigError
from ostler.textanswers import Answer, ask
from ostler.model import find_root, load

PROTOCOL_VERSION = "2025-06-18"
SEARCH_ROOTS = "books,pages,manuals,systems,docs,milestones"
ALLOWED_ROOTS = frozenset(SEARCH_ROOTS.split(","))
SEARCH_LIMIT = 8
SEARCH_LIMIT_MAX = 20

INSTRUCTIONS = (
    "ostler searches the product knowledge: the service books (what the app does today, its rules, journeys and "
    "decisions), the manuals and their use cases, the product, team and company pages, the system designs, the docs "
    "and the milestones. Use the search tool to read what a person meets today and why the business wants it. "
    "A use case says whether a test plays it, which milestone promises it, or what the app lacks."
)

SEARCH_TOOL: dict[str, Any] = {
    "name": "search",
    "description": (
        "Search the product knowledge: the service books (what the app does today, its rules, journeys and "
        "decisions), the manuals and their use cases, the product, team and company pages, the system designs, the docs "
        "and the milestones. Each hit carries its whole section. A search that could not run comes back as an error. "
        "Use it to learn what a person meets today and why the business wants it."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "q": {"type": "string", "description": "The words to search for."},
            "kind": {"type": "string", "description": "Keep one kind of hit, such as use-case, rule, journey or decision."},
            "root": {
                "type": "string",
                "description": f"Comma list of business roots to read (default {SEARCH_ROOTS}; each is allowed).",
            },
            "service": {"type": "string", "description": "Keep only the book of this service, by its name such as web."},
            "limit": {
                "type": "integer",
                "description": f"Most hits to return (default {SEARCH_LIMIT}, at most {SEARCH_LIMIT_MAX}).",
            },
        },
        "required": ["q"],
    },
}

Send = Callable[[dict[str, Any]], None]
Searcher = Callable[[str, str | None, str, str | None, int], Answer]


def _server_version() -> str:
    try:
        return version("ostler")
    except PackageNotFoundError:
        return "0"


def _validate_roots(raw: str) -> str:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        return SEARCH_ROOTS
    disallowed = [part for part in parts if part not in ALLOWED_ROOTS]
    if disallowed:
        allowed = ", ".join(sorted(ALLOWED_ROOTS))
        bad = ", ".join(disallowed)
        raise ValueError(f"root {bad!r} is outside business knowledge; allowed roots: {allowed}.")
    return ",".join(parts)


def _default_searcher(cwd: Path | None) -> Searcher:
    def _search(q: str, kind: str | None, root: str, service: str | None, limit: int) -> Answer:
        base = cwd if cwd is not None else Path.cwd()
        with index_mod.session(find_root(base)):
            graph = load(cwd, plans=False)
            return ask(graph, q, etype=kind, root=root, limit=limit, service=service, full=True)

    return _search


def _hit_text(hit: dict[str, Any]) -> str:
    return f"{hit['root']} {hit['path']} {hit.get('heading') or ''}".rstrip() + "".join(f"\n{hit[key]}" for key in ("status", "body") if hit.get(key))


def _tool_result(text: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


class Server:
    """Stdio JSON-RPC 2.0 MCP server exposing read-only business search."""

    def __init__(self, send: Send, searcher: Searcher) -> None:
        self._send = send
        self._searcher = searcher

    def serve(self, lines: Iterable[str]) -> None:
        for line in lines:
            if line.strip():
                self.handle(json.loads(line))

    def handle(self, message: dict[str, Any]) -> None:
        if "id" not in message or "method" not in message:
            return
        method = message["method"]
        params = message.get("params") or {}
        if method == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ostler", "version": _server_version()},
                "instructions": INSTRUCTIONS,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [SEARCH_TOOL]}
        elif method == "tools/call":
            result = self._call(params.get("name", ""), params.get("arguments") or {})
        else:
            self._send({
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": {"code": -32601, "message": f"method not found: {method}"},
            })
            return
        self._send({"jsonrpc": "2.0", "id": message["id"], "result": result})

    def _call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name != "search":
            return _tool_result(f"unknown tool: {name}", error=True)
        q = str(arguments.get("q") or "").strip()
        if not q:
            return _tool_result("search needs q.", error=True)
        try:
            limit = min(max(int(arguments.get("limit") or SEARCH_LIMIT), 1), SEARCH_LIMIT_MAX)
        except (TypeError, ValueError):
            return _tool_result("limit must be an integer.", error=True)
        try:
            root = _validate_roots(str(arguments.get("root") or SEARCH_ROOTS))
        except ValueError as exc:
            return _tool_result(str(exc), error=True)
        kind = str(arguments.get("kind") or "").strip() or None
        service = str(arguments.get("service") or "").strip() or None
        try:
            answer = self._searcher(q, kind, root, service, limit)
        except (ConfigError, OSError, ValueError, RuntimeError, layout_mod.LayoutMoveRequired) as exc:
            return _tool_result(f"ostler search failed: {exc}", error=True)
        said = [_hit_text(hit) for hit in answer.hits] or [answer.nothing(q)]
        return _tool_result("\n\n".join([*said, *(f"note: {notice}" for notice in answer.notices)]))


def run(cwd: Path | None = None) -> int:
    """Serve MCP over stdin/stdout until the session closes stdin."""

    def send(message: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    Server(send, _default_searcher(cwd)).serve(sys.stdin)
    return 0
