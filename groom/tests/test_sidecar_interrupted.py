from __future__ import annotations

import json
from pathlib import Path

import pytest

from groom import discovery, sidecar


def _write_run(runs_dir: Path, payload: dict[str, object]) -> None:
    run_dir = runs_dir / "001-run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "checkpoint.json").write_text(json.dumps({"engine": "pyflow", "state": "build"}))
    (run_dir / "run.json").write_text(json.dumps(payload))


def test_sidecar_terminal_reports_interrupted_at(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sidecar, "RUNS_DIR", tmp_path)
    _write_run(tmp_path, {"terminal": None, "interrupted_at": "2026-12-20T00:00:00+00:00"})
    assert sidecar._terminal() == "interrupted"

    _write_run(tmp_path, {"terminal": None, "interrupted_at": None})
    assert sidecar._terminal() == ""


def test_discovery_current_run_state_reports_interrupted_at(monkeypatch: pytest.MonkeyPatch) -> None:
    files = {
        "001-run/checkpoint.json": json.dumps({"engine": "pyflow", "state": "build"}),
        "001-run/run.json": json.dumps({"terminal": None, "interrupted_at": "2026-12-20T00:00:00+00:00"}),
    }
    monkeypatch.setattr(discovery.docker_io, "list_run_dirs", lambda _vol: ["001-run"])
    monkeypatch.setattr(discovery.docker_io, "read_file", lambda _vol, rel: files.get(rel))
    assert discovery._current_run_state("runs-vol") == ("build", "interrupted")

    files["001-run/run.json"] = json.dumps({"terminal": None, "interrupted_at": None})
    assert discovery._current_run_state("runs-vol") == ("build", "")
