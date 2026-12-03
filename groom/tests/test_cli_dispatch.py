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


def test_enqueue_json_prints_item_and_run_id(serve: _Serve, capsys: pytest.CaptureFixture[str], tmp_path: Path):
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})

    cli.main(["dispatch", "enqueue", "coder", "--params", '{"epic": "E1"}', "--dir", str(tmp_path), "--json"])

    assert json.loads(capsys.readouterr().out) == {"item_id": "abc123", "run_id": "abc123", "workflow": "coder"}
    assert serve.calls == [
        ("POST", "/api/dispatch/coder/items", {"params": {"epic": "E1"}, "launch_dir": str(tmp_path)})
    ]


def test_enqueue_prints_the_item_and_its_run_for_a_person(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})

    cli.main(["dispatch", "enqueue", "coder", "--params", "{}"])

    assert capsys.readouterr().out.strip() == "enqueued abc123 onto coder, run abc123"


def test_enqueue_refusal_names_the_param_and_exits_1(serve: _Serve, capsys: pytest.CaptureFixture[str]):
    serve.replies[("POST", "/api/dispatch/coder/items")] = (
        422,
        {"ok": False, "error": "unknown param: colour", "unknown": ["colour"], "missing": []},
    )

    with pytest.raises(SystemExit) as refused:
        cli.main(["dispatch", "enqueue", "coder", "--params", '{"colour": "x"}'])

    assert refused.value.code == 1
    assert "unknown param: colour" in capsys.readouterr().err


def test_enqueue_sends_cwd_as_launch_dir(
    serve: _Serve, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    serve.replies[("POST", "/api/dispatch/coder/items")] = (201, {"ok": True, "item": ITEM, "run_id": "abc123"})
    monkeypatch.chdir(tmp_path)

    cli.main(["dispatch", "enqueue", "coder", "--params", "{}"])

    assert serve.calls[0][2] == {"params": {}, "launch_dir": os.getcwd()}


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
        ["dispatch", "enqueue", "coder", "--params", "{}"],
        ["dispatch", "items", "coder"],
        ["dispatch", "cancel", "coder", "abc123"],
        ["dispatch", "stop", "coder", "abc123"],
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
