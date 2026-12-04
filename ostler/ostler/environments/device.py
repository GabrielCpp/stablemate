"""The undo commands a `device:` step records at bring-up and `ostler env down` replays."""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

DEVICE_UNDO_FILE = "device-undo.json"
UNDO_TIMEOUT = 60


def run_undo(directory: Path, logger: logging.Logger | None = None) -> None:
    """Run the undo commands a bring-up recorded in *directory*, last first, then delete the record. One that fails or times out is logged and skipped."""
    log = logger or logging.getLogger(__name__)
    path = directory / DEVICE_UNDO_FILE
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    except (OSError, ValueError) as exc:
        log.warning("device undo file %s is unreadable: %s", path, exc)
        entries = []
    for entry in reversed(entries):
        try:
            done = subprocess.run(["/bin/sh", "-c", entry["run"]], cwd=entry["working-directory"],
                                  env={**os.environ, **entry["env"]}, capture_output=True, text=True,
                                  timeout=UNDO_TIMEOUT, check=False)
        except (OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
            log.warning("device undo %s failed: %s", entry.get("name"), exc)
            continue
        if done.returncode != 0:
            log.warning("device undo %s exited %s: %s", entry.get("name"), done.returncode, done.stderr.strip())
    path.unlink(missing_ok=True)
