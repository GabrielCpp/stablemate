"""The installed workflows groom can queue, read from workhorse's catalog."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time

from workhorse.catalog import CatalogEntry

logger = logging.getLogger(__name__)

CATALOG_COMMAND = [sys.executable, "-m", "workhorse.catalog", "--json"]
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
    """Every installed workflow, keyed by name, asked of workhorse at most once per TTL."""
    global _CACHED
    with _LOCK:
        if _CACHED is not None and time.monotonic() - _CACHED[0] < TTL_S:
            return _CACHED[1]
        entries = _read()
        if entries is None:
            return {}
        _CACHED = (time.monotonic(), entries)
        return entries


def _read() -> dict[str, CatalogEntry] | None:
    try:
        done = subprocess.run(
            CATALOG_COMMAND, capture_output=True, text=True, timeout=TIMEOUT_S, check=True
        )
        rows = json.loads(done.stdout)
        return {entry.workflow: entry for entry in map(CatalogEntry.model_validate, rows)}
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("dispatch: could not read the workflow catalog", exc_info=True)
        return None
