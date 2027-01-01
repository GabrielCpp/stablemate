from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_video_records(spec_dir: Path) -> list[dict[str, Any]]:
    ledger_path = spec_dir / "qa" / "qa-run.ndjson"
    records = [
        json.loads(line)
        for line in ledger_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return [rec for rec in records if rec.get("kind") == "video"]


def manifest_video_paths(spec_dir: Path) -> list[str]:
    manifest = json.loads((spec_dir / "qa" / "run-manifest.json").read_text(encoding="utf-8"))
    return [str(item["path"]) for item in manifest["artifacts"] if item["kind"] == "video"]


def recording_rows(report_md: str, target: str) -> list[str]:
    prefix = f"| Recording (`{target}`) |"
    return [line for line in report_md.splitlines() if line.startswith(prefix)]


def assert_single_video_in_manifest_and_report(
    spec_dir: Path,
    video_rel: str,
    *,
    target: str,
    report_md: str | None = None,
) -> str:
    assert manifest_video_paths(spec_dir) == [video_rel]
    text = (spec_dir / "qa-report.md").read_text(encoding="utf-8") if report_md is None else report_md
    rows = recording_rows(text, target)
    assert len(rows) == 1
    assert video_rel in rows[0]
    return text.split("## Scenarios, step by step", 1)[1]
