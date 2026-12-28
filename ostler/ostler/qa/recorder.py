from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from ostler.qa.manifest import RunManifest
from ostler.qa.report import REPORT_FILE
from ostler.qa.session import QaSession, clear_ledger


def safe_name(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-._") or "entry"


def open_recorder(spec_dir: Path, service: str, *, append: bool, prefix: str = "layered") -> QaSession:
    if append and (spec_dir / "qa" / "qa-run.ndjson").is_file():
        session = QaSession(spec_dir)
        run_id = f"{prefix}-{service}-{uuid.uuid4().hex[:8]}"
        manifest = RunManifest(spec_dir, run_id)
        if manifest.path.is_file():
            try:
                manifest.data = json.loads(manifest.path.read_text(encoding="utf-8"))
                run_id = str(manifest.data.get("runId") or run_id)
            except json.JSONDecodeError:
                pass
        session._manifest = manifest
        session._data = {
            "run_id": run_id,
            "story": service,
            "env": {},
            "captures": {},
            "daemons": [],
            "step_count": 0,
            "assert_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "started_monotonic": 0.0,
            "started_wall": 0.0,
        }
        return session
    clear_ledger(spec_dir)
    (spec_dir / "qa-evidence.json").unlink(missing_ok=True)
    (spec_dir / REPORT_FILE).unlink(missing_ok=True)
    session = QaSession.create(spec_dir, f"{prefix}-{uuid.uuid4().hex[:8]}", service, {})
    session.write_session_start()
    return session


def existing_criteria(spec_dir: Path) -> list[str]:
    evidence = spec_dir / "qa-evidence.json"
    if not evidence.is_file():
        return []
    try:
        data = json.loads(evidence.read_text(encoding="utf-8"))
        return [str(row["id"]) for row in data.get("criteria", []) if isinstance(row, dict) and row.get("id")]
    except (json.JSONDecodeError, OSError):
        return []
