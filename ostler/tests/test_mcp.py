from __future__ import annotations

import io
import json
from typing import Any

from ostler.mcp import PROTOCOL_VERSION, SEARCH_ROOTS, Server
from ostler.textanswers import Answer, SearchFailed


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

    def _searcher(q: str, kind: str | None, root: str, service: str | None, limit: int) -> Answer:
        seen.append((q, kind, root, service, limit))
        return Answer([
            {"root": "books", "path": "services/app/rules.py", "heading": "Billing", "body": "Charge monthly."},
            {"root": "pages", "path": "product/pricing.md", "heading": "", "body": "Free tier ends at 3 seats."},
        ], ["books", "pages"])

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


def _asked(searcher) -> dict[str, Any]:
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search", "arguments": {"q": "ghost"}}}
    return _rpc([ask], searcher)[0]["result"]


def test_a_search_that_finds_nothing_names_where_it_looked_and_is_no_error() -> None:
    result = _asked(lambda *_args: Answer([], ["books", "pages"]))
    assert result == {"content": [{"type": "text", "text": "nothing found: no page of books, pages says 'ghost'"}], "isError": False}


def test_a_search_that_could_not_run_is_an_error() -> None:
    def _broken(*_args):
        raise SearchFailed("the index cannot be read")

    result = _asked(_broken)
    assert result["isError"] is True
    assert "the index cannot be read" in result["content"][0]["text"]


def test_a_hit_shows_its_status_and_the_notices_follow_the_hits() -> None:
    hit = {"root": "manuals", "path": "manuals/desk.md", "heading": "U1", "body": "Lend a drill.", "status": "a test plays every step"}
    result = _asked(lambda *_args: Answer([hit], ["manuals"], ["the last edits may be missing"]))
    assert result["content"][0]["text"] == (
        "manuals manuals/desk.md U1\na test plays every step\nLend a drill.\n\nnote: the last edits may be missing")
