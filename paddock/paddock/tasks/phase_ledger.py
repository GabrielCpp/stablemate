"""The phases a round launched, how each ended and how long each ran, across every segment of the round."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from paddock.runner import Run
from paddock.tasks import tree

INTERRUPTED_RC = 130


def ledger_path(run: Run) -> Path:
    return tree.round_dir(run, "build") / "build.json"


def phases_of(run: Run) -> list[dict[str, Any]]:
    path = ledger_path(run)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def _write(run: Run, phases: list[dict[str, Any]]) -> None:
    ledger_path(run).parent.mkdir(parents=True, exist_ok=True)
    run.write_json(ledger_path(run), phases)


def record(run: Run, phase: str, *, rc: int, wall_s: float) -> None:
    """Append one phase's outcome to the round's ledger, rewritten after each phase."""
    _write(run, [*phases_of(run), {"phase": phase, "rc": rc, "wall_s": round(wall_s, 1)}])


def interrupted(rc: int | None) -> bool:
    """Whether a phase's exit code says it was stopped, not that it finished."""
    return rc is None or rc == INTERRUPTED_RC or rc < 0


def latest_phase(run: Run, phase: str) -> dict[str, Any] | None:
    """The most recent ledger entry for *phase*, or None before it was launched."""
    entries = [entry for entry in phases_of(run) if entry["phase"] == phase]
    return entries[-1] if entries else None


def begin_phase(run: Run, phase: str, run_dir: str) -> None:
    """Open a new entry of *phase*, whose first segment starts now."""
    entry = {"phase": phase, "run_dir": run_dir, "rc": None, "wall_s": 0.0, "since": time.time()}
    _write(run, [*phases_of(run), entry])


def _lost_segment(entry: dict[str, Any], runs: Path) -> float:
    """How long the open segment of *entry* ran before it was killed, read off the last file its run wrote."""
    since = entry.get("since")
    if since is None or not entry.get("run_dir"):
        return 0.0
    written = [path.stat().st_mtime for path in (runs / str(entry["run_dir"])).rglob("*") if path.is_file()]
    return max(0.0, max(written, default=float(since)) - float(since))


def resume_phase(run: Run, phase: str, runs: Path) -> None:
    """Start another segment of the latest entry of *phase*, counting a segment that was killed before it closed."""
    phases = phases_of(run)
    entry = next(e for e in reversed(phases) if e["phase"] == phase)
    entry["wall_s"] = round(float(entry["wall_s"]) + _lost_segment(entry, runs), 1)
    entry["since"] = time.time()
    _write(run, phases)


def end_phase(run: Run, phase: str, *, rc: int | None, wall_s: float) -> None:
    """Close the latest entry of *phase*, adding this segment's wall time to what earlier segments spent."""
    phases = phases_of(run)
    entry = next(e for e in reversed(phases) if e["phase"] == phase)
    entry["rc"] = rc
    entry["wall_s"] = round(float(entry["wall_s"]) + wall_s, 1)
    entry["since"] = None
    _write(run, phases)
