"""Video recording collection and step-to-timestamp placement for QA reports."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_RECORDING_METADATA_KEYS = (
    "durationSeconds",
    "width",
    "height",
    "actionStartOffsetMs",
    "actionEndOffsetMs",
)


def collect_recordings(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect unique video recordings from the run ledger, preserving order and metadata."""
    recordings: list[dict[str, Any]] = []
    by_path: dict[str, dict[str, Any]] = {}
    for record in log:
        if record.get("kind") != "video" or not record.get("path"):
            continue
        path = str(record["path"])
        existing = by_path.get(path)
        if existing is None:
            entry: dict[str, Any] = {
                "target": str(record.get("target", "")),
                "path": path,
                **{key: record.get(key) for key in _RECORDING_METADATA_KEYS},
            }
            by_path[path] = entry
            recordings.append(entry)
        else:
            if not existing["target"] and record.get("target"):
                existing["target"] = str(record["target"])
            for key in _RECORDING_METADATA_KEYS:
                if existing[key] is None and record.get(key) is not None:
                    existing[key] = record.get(key)
    return recordings


def place_in_recordings(scenarios: list[dict[str, Any]], recordings: list[dict[str, Any]]) -> None:
    """Give every step the recording knows about a ``video`` placement."""
    by_target = {r["target"]: r for r in recordings if r.get("actionStartOffsetMs") is not None}
    for scenario in scenarios:
        recording = by_target.get(scenario["target"])
        for step in scenario["steps"]:
            step["video"] = _video_placement(step, recording) if recording else None


def _video_placement(step: Mapping[str, Any], recording: Mapping[str, Any]) -> dict[str, Any] | None:
    started = step.get("startedOffsetMs")
    if started is None:
        return None
    origin = int(recording["actionStartOffsetMs"])
    duration = recording.get("durationSeconds")
    if duration is None:
        end_offset = recording.get("actionEndOffsetMs")
        duration = (int(end_offset) - origin) / 1000 if end_offset is not None else None
    ended = step.get("endedOffsetMs")
    at = (int(started) - origin) / 1000
    until = (int(ended) - origin) / 1000 if ended is not None else at
    if until < 0 or (duration is not None and at > duration):
        return None
    at = max(at, 0.0)
    if duration is not None:
        until = min(until, float(duration))
    return {"path": recording["path"], "at": round(at, 3), "until": round(max(until, at), 3)}
