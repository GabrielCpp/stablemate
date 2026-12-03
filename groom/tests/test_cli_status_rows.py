"""`groom status` reads rows from a running server, which may be an older build than the CLI."""
from __future__ import annotations

import io
import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from workhorse import control

from groom import cli

OLDER_SERVER_ROW = {
    "run_id": "p3f2270db",
    "workflow": "coder",
    "run_dir": "/home/me/repo/.agents/runs/coder-p3f2270db",
    "node": "qa-book",
    "node_elapsed_s": 1973.9,
    "turn_active": True,
    "turn_elapsed_s": 1981.0,
    "turn_idle_s": 8.7,
    "wait_kind": "",
    "wait_elapsed_s": 0.0,
    "gas": None,
    "last_beat_ts": 1796333409.0,
    "alive": True,
}


def _serve(rows: list[dict]):
    return patch("urllib.request.urlopen", lambda url, timeout=0.0: io.BytesIO(json.dumps(rows).encode()))


def test_status_of_an_older_server_names_the_skew_instead_of_crashing(capsys: pytest.CaptureFixture[str]) -> None:
    with _serve([OLDER_SERVER_ROW]), pytest.raises(SystemExit) as exit_info:
        cli.status(run="p3f2270db")
    assert exit_info.value.code == 1
    assert "older than this groom" in capsys.readouterr().err


def test_json_status_of_an_older_server_prints_the_rows_as_sent(capsys: pytest.CaptureFixture[str]) -> None:
    with _serve([OLDER_SERVER_ROW]):
        cli.status(run="p3f2270db", as_json=True)
    assert json.loads(capsys.readouterr().out) == [OLDER_SERVER_ROW]


def _live_row(run_dir: str) -> dict:
    return {
        **{k: v for k, v in OLDER_SERVER_ROW.items() if k != "alive"},
        "run_dir": run_dir,
        "node": "start",
        "wait_kind": "operator",
        "wait_elapsed_s": 60.0,
        "status": "blocked",
        "question": "",
        "pid": None,
        "last_beat_ts": time.time(),
    }


def test_status_shows_the_socket_state_beside_the_telemetry_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    def send(run_dir, request, *, timeout=5.0):
        assert request.action == control.STATUS
        return {"attached": True, "state": "qa", "flow": "Coder", "waiting_on": ""}

    monkeypatch.setattr(control, "send", send)
    with _serve([_live_row(str(tmp_path))]):
        cli.status(run="p3f2270db")
    out = capsys.readouterr().out
    assert "node    : start" in out
    assert "from telemetry" in out
    assert "state   : Coder.qa" in out
    assert "control socket" in out


def test_status_says_so_when_the_socket_gives_no_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    def send(run_dir, request, *, timeout=5.0):
        raise FileNotFoundError(run_dir)

    monkeypatch.setattr(control, "send", send)
    with _serve([_live_row(str(tmp_path))]):
        cli.status(run="p3f2270db")
    out = capsys.readouterr().out
    assert "node    : start" in out
    assert "the control socket gave no answer" in out
    assert "state   :" not in out
