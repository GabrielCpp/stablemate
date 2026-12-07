"""`groom dispatch` verbs and the status line a blocked run prints, as an agent reads them."""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from groom import alerts, cli, state
from groom.models import GateInfo, RunTelemetry


class _Serve:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []
        self.replies: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length)) if length else None
                outer.calls.append((self.command, self.path, body))
                status, payload = outer.replies.get((self.command, self.path), (404, {"ok": False}))
                raw = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = do_DELETE = _answer

            def log_message(self, format: str, *args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Serve]:
    fake = _Serve()
    monkeypatch.setenv("GROOM_URL", fake.url)
    yield fake
    fake.stop()


ITEM = {"item_id": "abc123", "run_id": "abc123", "queue": "coder", "status": "running"}

CODER_QUEUE = {
    "name": "coder",
    "command": "workhorse-coder",
    "flow": "default",
    "concurrency": 1,
    "running": 0,
    "pending": 0,
    "registered": False,
    "params": [
        {"name": "mode", "type": "select", "required": False, "default": "all", "choices": ["all", "epic", "story"]},
        {"name": "epic", "type": "string", "required": False, "default": "", "choices": None},
        {"name": "worktree", "type": "boolean", "required": False, "default": True, "choices": None},
    ],
}


def test_enqueue_json_prints_item_and_run_id(serve: _Serve, capsys: pytest.CaptureFixture[str], tmp_path: Path):
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})

    cli.main(["dispatch", "enqueue", "coder", "--mode", "epic", "--epic", "E1", "--no-worktree", "--dir", str(tmp_path), "--json"])

    assert json.loads(capsys.readouterr().out) == {"item_id": "abc123", "run_id": "abc123", "workflow": "coder"}
    assert serve.calls[-1] == (
        "POST",
        "/api/dispatch/coder/items",
        {"params": {"mode": "epic", "epic": "E1", "worktree": False}, "launch_dir": str(tmp_path)},
    )


def test_enqueue_prints_the_item_and_its_run_for_a_person(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})

    cli.main(["dispatch", "enqueue", "coder"])

    assert capsys.readouterr().out.strip() == "enqueued abc123 onto coder, run abc123"


def test_enqueue_refuses_unknown_flag_and_invalid_choice(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})

    with pytest.raises(SystemExit) as refused:
        cli.main(["dispatch", "enqueue", "coder", "--colour", "x"])
    assert refused.value.code == 2

    with pytest.raises(SystemExit) as bad_choice:
        cli.main(["dispatch", "enqueue", "coder", "--mode", "bogus"])
    assert bad_choice.value.code == 2
    assert "all, epic, story" in capsys.readouterr().err


def test_enqueue_run_id_names_the_run_it_asks_for(serve: _Serve, capsys: pytest.CaptureFixture[str], tmp_path: Path):
    named = {**ITEM, "item_id": "coder-S-12", "run_id": "coder-S-12"}
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": named, "run_id": "coder-S-12"})

    cli.main(["dispatch", "enqueue", "coder", "--run-id", "coder-S-12", "--dir", str(tmp_path)])

    assert serve.calls[-1][2] == {"params": {}, "launch_dir": str(tmp_path), "run_id": "coder-S-12"}
    assert capsys.readouterr().out.strip() == "enqueued coder-S-12 onto coder, run coder-S-12"


def test_enqueue_says_why_groom_refused_the_run_id(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})
    reason = "run id coder-S-12 is held by an item still pending or running"
    serve.replies[("POST", "/api/dispatch/coder/items")] = (409, {"ok": False, "error": reason})

    with pytest.raises(SystemExit) as refused:
        cli.main(["dispatch", "enqueue", "coder", "--run-id", "coder-S-12"])

    assert refused.value.code == 1
    assert capsys.readouterr().err.strip() == f"error: {reason}"


def test_enqueue_sends_cwd_as_launch_dir(
    serve: _Serve, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    serve.replies[("GET", "/api/dispatch/queues")] = (200, {"queues": [CODER_QUEUE]})
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})
    monkeypatch.chdir(tmp_path)

    cli.main(["dispatch", "enqueue", "coder"])

    assert serve.calls[-1][2] == {"params": {}, "launch_dir": os.getcwd()}


def test_add_remove_and_reload_dispatch_workflows(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("POST", "/api/dispatch/workflows")] = (
        201,
        {"ok": True, "workflow": "ext", "path": "/opt/ext", "command": "/opt/ext", "flow": "default"},
    )
    serve.replies[("DELETE", "/api/dispatch/workflows/ext")] = (200, {"ok": True, "workflow": "ext"})
    serve.replies[("POST", "/api/dispatch/reload")] = (200, {"ok": True, "queues": [CODER_QUEUE]})

    cli.main(["dispatch", "add", "/opt/ext"])
    cli.main(["dispatch", "remove", "ext"])
    cli.main(["dispatch", "reload"])

    out = capsys.readouterr().out
    assert "added ext (/opt/ext)" in out
    assert "removed ext" in out
    assert "coder" in out


def test_cancel_and_stop_exit_1_when_item_is_in_wrong_state(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("DELETE", "/api/dispatch/coder/items/abc123")] = (200, {"ok": False})
    serve.replies[("POST", "/api/dispatch/coder/items/abc123/stop")] = (201, {"ok": False})

    with pytest.raises(SystemExit) as c_exit:
        cli.main(["dispatch", "cancel", "coder", "abc123"])
    assert c_exit.value.code == 1

    with pytest.raises(SystemExit) as s_exit:
        cli.main(["dispatch", "stop", "coder", "abc123"])
    assert s_exit.value.code == 1


def test_items_shows_each_items_state(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("GET", "/api/dispatch/coder/items")] = (
        200,
        {"items": [{**ITEM, "state": "waiting on you", "params": {"epic": "E1"}}]},
    )

    cli.main(["dispatch", "items", "coder"])

    out = capsys.readouterr().out
    assert "abc123" in out
    assert "waiting on you" in out


def test_cancel_and_stop_name_the_workflow_and_the_item(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("DELETE", "/api/dispatch/coder/items/abc123")] = (200, {"ok": True})
    serve.replies[("POST", "/api/dispatch/coder/items/abc123/stop")] = (201, {"ok": True})

    cli.main(["dispatch", "cancel", "coder", "abc123"])
    cli.main(["dispatch", "stop", "coder", "abc123"])

    assert [(m, p) for m, p, _ in serve.calls] == [
        ("DELETE", "/api/dispatch/coder/items/abc123"),
        ("POST", "/api/dispatch/coder/items/abc123/stop"),
    ]
    assert capsys.readouterr().out.splitlines() == ["cancelled abc123", "stopped abc123"]


def test_an_unknown_item_is_refused_by_name_and_exits_1(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("DELETE", "/api/dispatch/coder/items/ghost")] = (
        404,
        {"ok": False, "error": "no such item on coder: ghost"},
    )

    with pytest.raises(SystemExit) as refused:
        cli.main(["dispatch", "cancel", "coder", "ghost"])

    assert refused.value.code == 1
    assert "no such item on coder: ghost" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["dispatch", "queues"],
        ["dispatch", "enqueue", "coder"],
        ["dispatch", "items", "coder"],
        ["dispatch", "cancel", "coder", "abc123"],
        ["dispatch", "stop", "coder", "abc123"],
        ["dispatch", "add", "/opt/ext"],
        ["dispatch", "remove", "ext"],
        ["dispatch", "reload"],
    ],
)
def test_dispatch_verbs_say_serve_is_down_and_change_nothing(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setenv("GROOM_URL", "http://127.0.0.1:9")

    with pytest.raises(SystemExit) as down:
        cli.main(argv)

    assert down.value.code == 1
    assert "groom serve is not reachable" in capsys.readouterr().err


def test_status_of_a_blocked_run_prints_question_and_answer_line(monkeypatch: pytest.MonkeyPatch):
    now = 1_000_000.0
    state.RUNS.clear()
    state.RUNS["run-q"] = RunTelemetry(
        run_id="run-q", workflow="coder", run_dir="/runs/run-q", first_seen_ts=now - 60, last_beat_ts=now - 1
    )
    gate = GateInfo(workflow_id="run-q", file_path="gate.md", question="Which database?")
    monkeypatch.setattr("groom.gates.resolve_block", lambda wf, tel, now=None: ("operator", 12.0, [gate]))
    try:
        rows = alerts.live_status(run="run-q", now=now)
    finally:
        state.RUNS.clear()

    text = cli._format_status(rows, now, detail=True)

    assert rows[0]["question"] == "Which database?"
    assert "question : Which database?" in text
    assert 'control  : workhorse-coder control --run run-q answer --text "<answer>"' in text
