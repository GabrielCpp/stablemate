"""`groom status` reads rows from a running server, which may be an older build than the CLI."""
from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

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
