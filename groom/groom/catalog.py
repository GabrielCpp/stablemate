"""Installed and manually registered workflows groom can queue, each probed via `<program> catalog`."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workhorse.catalog import CatalogEntry, CatalogParam

from groom import settings

logger = logging.getLogger(__name__)

SCRIPT_PREFIX = "workhorse-"
TIMEOUT_S = 30
TTL_S = 60.0

_LOCK = threading.Lock()
_CACHED: tuple[float, float, dict[str, CatalogEntry], frozenset[str]] | None = None
_REGISTERED: frozenset[str] = frozenset()


def reset() -> None:
    """Forget the cached catalog."""
    global _CACHED, _REGISTERED
    with _LOCK:
        _CACHED = None
        _REGISTERED = frozenset()


def resolve_executable(raw: str) -> Path:
    """Resolve a user-supplied workflow executable path (expanding `~` / env vars or looking up on PATH)."""
    text = raw.strip()
    if not text:
        raise ValueError("workflow path cannot be empty")
    expanded = os.path.expandvars(os.path.expanduser(text))
    candidate = Path(expanded)
    if candidate.is_file():
        resolved = candidate.resolve()
    elif os.sep not in expanded and (os.altsep is None or os.altsep not in expanded):
        found = shutil.which(expanded)
        if not found:
            raise ValueError(f"workflow executable not found: {raw}")
        resolved = Path(found).resolve()
    else:
        raise ValueError(f"workflow executable not found: {raw}")
    if not os.access(resolved, os.X_OK):
        raise ValueError(f"workflow path is not executable: {resolved}")
    return resolved


def _command_for(entry: CatalogEntry, script: Path) -> str:
    """Keep bare command name when PATH resolves it to the same executable, else pin the full path."""
    resolved_script = script.resolve()
    on_path = shutil.which(entry.command)
    if on_path and Path(on_path).resolve() == resolved_script:
        return entry.command
    return str(resolved_script)


def probe(raw_path: str) -> tuple[CatalogEntry, Path]:
    """Validate an executable path by running `<path> catalog` and returning its entry and resolved path."""
    script = resolve_executable(raw_path)
    try:
        done = subprocess.run(
            [str(script), "catalog"], capture_output=True, text=True, timeout=TIMEOUT_S, check=True
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{script} timed out after {TIMEOUT_S}s running `catalog`") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise ValueError(f"{script} failed running `catalog`: {detail.strip()}") from exc
    try:
        entry = CatalogEntry.model_validate_json(done.stdout)
    except ValueError as exc:
        raise ValueError(f"{script} did not print a valid workflow catalog entry: {exc}") from exc
    return entry.model_copy(update={"command": _command_for(entry, script)}), script


def load() -> dict[str, CatalogEntry]:
    """Every available workflow, keyed by name, asked of each source at most once per TTL or config edit."""
    global _CACHED, _REGISTERED
    mtime = settings.config_mtime()
    with _LOCK:
        if (
            _CACHED is not None
            and _CACHED[1] == mtime
            and time.monotonic() - _CACHED[0] < TTL_S
        ):
            return _CACHED[2]
        entries, registered = _read()
        _REGISTERED = registered
        if not entries:
            return {}
        _CACHED = (time.monotonic(), mtime, entries, registered)
        return entries


def registered_names() -> frozenset[str]:
    """Workflow names currently supplied by `[groom] workflows` from the last catalog load."""
    with _LOCK:
        return _REGISTERED


def _path_scripts() -> list[Path]:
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


def _registered_scripts() -> list[Path]:
    resolved: list[Path] = []
    seen: set[Path] = set()
    for raw in settings.registered_workflows():
        try:
            path = resolve_executable(raw)
        except ValueError as exc:
            logger.warning("dispatch: skipping registered workflow %r: %s", raw, exc)
            continue
        if path not in seen:
            seen.add(path)
            resolved.append(path)
    return resolved


def _ask(script: Path) -> CatalogEntry | None:
    try:
        done = subprocess.run(
            [str(script), "catalog"], capture_output=True, text=True, timeout=TIMEOUT_S, check=True
        )
        entry = CatalogEntry.model_validate_json(done.stdout)
        return entry.model_copy(update={"command": _command_for(entry, script)})
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("dispatch: %s printed no workflow catalog entry", script.name, exc_info=True)
        return None


def _read() -> tuple[dict[str, CatalogEntry], frozenset[str]]:
    path_scripts = _path_scripts()
    reg_scripts = _registered_scripts()
    all_scripts = list(dict.fromkeys([*path_scripts, *reg_scripts]))
    if not all_scripts:
        return {}, frozenset()
    with ThreadPoolExecutor(max_workers=len(all_scripts)) as pool:
        probed = dict(zip(all_scripts, pool.map(_ask, all_scripts), strict=True))
    entries: dict[str, CatalogEntry] = {}
    registered: set[str] = set()
    for script in path_scripts:
        entry = probed.get(script)
        if entry is not None:
            entries[entry.workflow] = entry
    for script in reg_scripts:
        entry = probed.get(script)
        if entry is not None:
            entries[entry.workflow] = entry
            registered.add(entry.workflow)
    return entries, frozenset(registered)


def register_workflow(raw_path: str) -> dict[str, str]:
    """Validate an external workflow executable, persist it in `[groom] workflows`, and reset cache."""
    entry, resolved = probe(raw_path)
    existing = settings.registered_workflows()
    resolved_str = str(resolved)
    updated: list[str] = []
    for item in existing:
        try:
            if resolve_executable(item) == resolved:
                continue
        except ValueError:
            pass
        updated.append(item)
    updated.append(resolved_str)
    settings.write_registered_workflows(updated)
    reset()
    return {
        "workflow": entry.workflow,
        "path": resolved_str,
        "command": entry.command,
        "flow": entry.flow,
    }


def _workspace_param(param: CatalogParam, workspaces: list[str]) -> CatalogParam:
    default = param.default if isinstance(param.default, str) and param.default in workspaces else None
    return param.model_copy(update={"type": "select", "default": default, "choices": list(workspaces)})


def effective_params(entry: CatalogEntry, workspaces: list[str] | None = None) -> list[CatalogParam]:
    """The entry's params with any string `workspace` param typed as a select of configured workspaces."""
    names = settings.configured_workspaces() if workspaces is None else workspaces
    return [
        _workspace_param(param, names) if param.name == "workspace" and param.type == "string" else param
        for param in entry.params
    ]


def unregister_workflow(workflow: str) -> bool:
    """Remove a manually registered workflow from `[groom] workflows` and reset cache."""
    existing = settings.registered_workflows()
    kept: list[str] = []
    removed = False
    for item in existing:
        matches = False
        try:
            entry, _ = probe(item)
            matches = entry.workflow == workflow
        except ValueError:
            matches = Path(item).name in (workflow, f"{SCRIPT_PREFIX}{workflow}")
        if matches:
            removed = True
        else:
            kept.append(item)
    if not removed:
        return False
    settings.write_registered_workflows(kept)
    reset()
    return True
