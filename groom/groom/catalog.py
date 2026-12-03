"""The installed workflows groom can queue, each read from the `workhorse-*` script dispatch launches."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workhorse.catalog import CatalogEntry

logger = logging.getLogger(__name__)

SCRIPT_PREFIX = "workhorse-"
TIMEOUT_S = 30
TTL_S = 60.0

_LOCK = threading.Lock()
_CACHED: tuple[float, dict[str, CatalogEntry]] | None = None


def reset() -> None:
    """Forget the cached catalog."""
    global _CACHED
    with _LOCK:
        _CACHED = None


def load() -> dict[str, CatalogEntry]:
    """Every installed workflow, keyed by name, asked of each script on PATH at most once per TTL."""
    global _CACHED
    with _LOCK:
        if _CACHED is not None and time.monotonic() - _CACHED[0] < TTL_S:
            return _CACHED[1]
        entries = _read()
        if not entries:
            return {}
        _CACHED = (time.monotonic(), entries)
        return entries


def _scripts() -> list[Path]:
    found: dict[str, Path] = {}
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder:
            continue
        try:
            candidates = sorted(Path(folder).glob(f"{SCRIPT_PREFIX}*"))
        except OSError:
            continue
        for path in candidates:
            if path.name not in found and path.is_file() and os.access(path, os.X_OK):
                found[path.name] = path
    return list(found.values())


def _ask(script: Path) -> CatalogEntry | None:
    try:
        done = subprocess.run(
            [str(script), "catalog"], capture_output=True, text=True, timeout=TIMEOUT_S, check=True
        )
        return CatalogEntry.model_validate_json(done.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("dispatch: %s printed no workflow catalog entry", script.name, exc_info=True)
        return None


def _read() -> dict[str, CatalogEntry]:
    scripts = _scripts()
    if not scripts:
        return {}
    with ThreadPoolExecutor(max_workers=len(scripts)) as pool:
        asked = list(pool.map(_ask, scripts))
    return {entry.workflow: entry for entry in asked if entry is not None}
