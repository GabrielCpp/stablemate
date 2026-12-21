"""A run's stops by cause, kills included, read from its events log and its spans."""

from __future__ import annotations

import json
from pathlib import Path

from groom import run_stops


def _log(folder: Path, *events: dict[str, object], tail: str = "") -> str:
    folder.mkdir(parents=True)
    (folder / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events) + tail)
    return str(folder)


def test_a_restart_with_no_recorded_stop_counts_as_a_kill(tmp_path: Path) -> None:
    run_dir = _log(
        tmp_path / "coder-r1",
        {"phase": "interrupted", "error": "stop command"},
        {"phase": "interrupted", "error": "ctrl-c"},
        {"phase": "rewind"},
        {"phase": "interrupted", "error": "antigravity CLI exited with code 1 for node 'dev': boom\nmore"},
        {"phase": "terminal", "terminal": "fail"},
        {"phase": "terminal", "terminal": "success"},
        tail='{"phase": "interr',
    )

    stops = run_stops.read(run_dir, processes=7)

    assert stops == run_stops.RunStops(
        stops={"stop command": 1, "Ctrl-C": 1, "antigravity CLI exited with code 1": 1, "killed": 2},
        rewinds=1,
    )


def test_a_run_whose_every_restart_is_recorded_has_no_kill(tmp_path: Path) -> None:
    run_dir = _log(tmp_path / "coder-r2", {"phase": "interrupted", "error": "stop command"})

    assert run_stops.read(run_dir, processes=2) == run_stops.RunStops(stops={"stop command": 1}, rewinds=0)


def test_a_run_folder_on_another_machine_reads_as_unknown(tmp_path: Path) -> None:
    assert run_stops.read(str(tmp_path / "gone"), processes=3) is None
