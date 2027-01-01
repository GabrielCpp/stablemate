"""Shared workhorse backend runner for groom attendants."""

from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from workhorse import profile as workhorse_profile
from workhorse.config_run import AgentResilience
from workhorse.runner import process as workhorse_process
from workhorse.runner.backends.registry import get_backend
from workhorse.runner.failure import BackendInvocationError, OutputParseError
from workhorse.runner.process import ProcessSupervisor

logger = logging.getLogger(__name__)

ATTEND_TURN_TIMEOUT_S = 1800.0
ATTEND_POWER = "high"


@dataclass
class _RunCallbacks:
    on_pid: Callable[[int], None]
    on_activity: Callable[[], None]
    returncode: int | None = None


_RUNS_LOCK = threading.Lock()
_RUNS: dict[str, _RunCallbacks] = {}


class _AttendSupervisor(ProcessSupervisor):
    """Supervisor that surfaces each attendant's child pid and return code by node id."""

    def register(self, node_id: str, callbacks: _RunCallbacks) -> None:
        with _RUNS_LOCK:
            _RUNS[node_id] = callbacks

    def unregister(self, node_id: str) -> None:
        with _RUNS_LOCK:
            _RUNS.pop(node_id, None)

    def spawn(
        self,
        cmd: list[str],
        node_id: str,
        *,
        resilience: AgentResilience,
        **popen_kwargs: Any,
    ) -> subprocess.Popen[str]:
        proc = super().spawn(cmd, node_id, resilience=resilience, **popen_kwargs)
        with _RUNS_LOCK:
            cb = _RUNS.get(node_id)
        if cb is not None:
            cb.on_pid(proc.pid)
        return proc

    def stream(
        self,
        cmd: list[str],
        node_id: str,
        timeout: float,
        on_line: Callable[[str], object],
        **options: Any,
    ) -> tuple[bool, int]:
        with _RUNS_LOCK:
            cb = _RUNS.get(node_id)

        def wrapped(line: str) -> object:
            result = on_line(line)
            if cb is not None:
                cb.on_activity()
            return result

        timed_out, returncode = super().stream(cmd, node_id, timeout, wrapped, **options)
        if cb is not None:
            cb.returncode = returncode
            cb.on_activity()
        return timed_out, returncode


_SUPERVISOR_LOCK = threading.Lock()
_SUPERVISOR: _AttendSupervisor | None = None


def _ensure_supervisor() -> _AttendSupervisor:
    global _SUPERVISOR
    with _SUPERVISOR_LOCK:
        if _SUPERVISOR is None:
            _SUPERVISOR = _AttendSupervisor()
            workhorse_process.install(_SUPERVISOR)
        return _SUPERVISOR


def _read_sid(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


class AttendProcess:
    """Handle for one attendant turn running on a workhorse backend thread."""

    def __init__(self, initial_session_id: str = "") -> None:
        self.pid: int | None = None
        self.session_id: str = initial_session_id
        self.returncode: int | None = None
        self._thread: threading.Thread | None = None

    def attach(self, thread: threading.Thread) -> None:
        self._thread = thread

    def wait(self) -> int | None:
        if self._thread is not None:
            self._thread.join()
        return self.returncode


def start_attendant(
    prompt: str,
    *,
    job_id: str,
    cli: str,
    profile: str = "",
    cwd: str = "",
    initial_session_id: str = "",
    on_pid: Callable[[int], None],
    on_session_id: Callable[[str], None],
) -> AttendProcess:
    """Start one attendant turn via workhorse's backend registry and return its handle."""
    backend = get_backend(cli)
    model, effort = workhorse_profile.resolve_power_settings(ATTEND_POWER, cli, None, profile)
    delegates = workhorse_profile.resolve_delegates_for(cli, profile)
    models = workhorse_profile.profile_models(cli, profile)
    node_id = f"attend:{job_id}"
    supervisor = _ensure_supervisor()
    handle = AttendProcess(initial_session_id=initial_session_id)

    def _run() -> None:
        with tempfile.TemporaryDirectory(prefix=f"groom-attend-{job_id}-") as tmp:
            tmp_dir = Path(tmp)
            sid_path = tmp_dir / "session_id.txt"
            prompt_path = tmp_dir / "prompt.md"

            def _record_pid(pid: int) -> None:
                handle.pid = pid
                on_pid(pid)

            def _check_sid() -> None:
                sid = _read_sid(sid_path)
                if sid and sid != handle.session_id:
                    handle.session_id = sid
                    on_session_id(sid)

            callbacks = _RunCallbacks(on_pid=_record_pid, on_activity=_check_sid)
            supervisor.register(node_id, callbacks)
            try:
                backend.run_turn(
                    prompt,
                    node_id,
                    sid_path,
                    model=model,
                    prompt_path=prompt_path,
                    timeout=ATTEND_TURN_TIMEOUT_S,
                    resilience=AgentResilience(),
                    cwd=cwd or None,
                    effort=effort,
                    delegates=delegates,
                    models=models,
                )
                _check_sid()
                handle.returncode = callbacks.returncode if callbacks.returncode is not None else 0
            except (BackendInvocationError, OutputParseError, ValueError, OSError):
                _check_sid()
                logger.exception("attend: runner failed for job %s on %s", job_id, cli)
                handle.returncode = callbacks.returncode if callbacks.returncode is not None else 1
            finally:
                supervisor.unregister(node_id)

    thread = threading.Thread(target=_run, name=f"attend-run-{job_id}", daemon=True)
    handle.attach(thread)
    thread.start()
    return handle
