from __future__ import annotations

import io
import json
from typing import Any

from ostler.mcp import PROTOCOL_VERSION, SEARCH_ROOTS, Server


def _rpc(lines: list[dict[str, Any]], searcher) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []
    server = Server(sent.append, searcher)
    server.serve(io.StringIO("\n".join(json.dumps(m) for m in lines) + "\n"))
    return sent


def test_initialize_ping_and_tools_list() -> None:
    def _unused(*_args):
        raise AssertionError("searcher should not run")

    out = _rpc(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
        ],
        _unused,
    )
    assert [m["id"] for m in out] == [1, 2, 3, 4]
    assert out[0]["result"]["protocolVersion"] == "2025-03-26"
    assert out[0]["result"]["serverInfo"]["name"] == "ostler"
    assert out[1]["result"] == {}
    tools = out[2]["result"]["tools"]
    assert [t["name"] for t in tools] == ["search"]
    assert out[3]["error"]["code"] == -32601


def test_search_formats_hits_and_clamps_limit() -> None:
    seen: list[tuple[Any, ...]] = []

    def _searcher(q: str, kind: str | None, root: str, service: str | None, limit: int) -> list[dict[str, Any]]:
        seen.append((q, kind, root, service, limit))
        return [
            {"root": "books", "path": "services/app/rules.py", "heading": "Billing", "body": "Charge monthly."},
            {"root": "pages", "path": "product/pricing.md", "heading": "", "body": "Free tier ends at 3 seats."},
        ]

    out = _rpc(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"q": "billing", "kind": "rule", "service": "app", "limit": 99}},
            },
        ],
        _searcher,
    )
    assert out[0]["result"]["protocolVersion"] == PROTOCOL_VERSION
    assert seen == [("billing", "rule", SEARCH_ROOTS, "app", 20)]
    res = out[1]["result"]
    assert res["isError"] is False
    text = res["content"][0]["text"]
    assert text == "books services/app/rules.py Billing\nCharge monthly.\n\npages product/pricing.md\nFree tier ends at 3 seats."


def test_search_rejects_non_business_roots_and_missing_q() -> None:
    def _unused(*_args):
        raise AssertionError("searcher should not run for invalid requests")

    out = _rpc(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search", "arguments": {"q": "auth", "root": "all"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "search", "arguments": {"q": "auth", "root": "books,specs"}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search", "arguments": {"q": "   "}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "other", "arguments": {}}},
        ],
        _unused,
    )
    for msg in out:
        assert msg["result"]["isError"] is True
    assert "allowed roots" in out[0]["result"]["content"][0]["text"]
    assert "specs" in out[1]["result"]["content"][0]["text"]


def test_search_empty_returns_none_marker() -> None:
    out = _rpc(
        [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search", "arguments": {"q": "ghost"}}}],
        lambda *_args: [],
    )
    assert out[0]["result"] == {"content": [{"type": "text", "text": "(none)"}], "isError": False}
