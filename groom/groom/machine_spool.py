"""What a worker keeps on its own disk for each run it started, so a lost link or a restart loses nothing."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from groom import procs
from groom.dispatch_launch import launch_run, read_receipt
from groom.machine_frames import CHUNK_BYTES, Signal
from workhorse import control
from workhorse._vendor.stablemate_core.proc import pid_start_token

CONSOLE = "console.log"
_RECORD = "record.json"
_RECEIPT = "receipt.json"
_TELEMETRY = "telemetry"
_UNSENT_NAMES = frozenset({control.SOCKET_FILE, control.POINTER_FILE})


@dataclass(frozen=True)
class RunRecord:
    """What the worker needs to find a run again after its own restart."""

    run_id: str
    workflow: str
    launch_dir: str
    attempt: float
    pid: int = 0
    start_token: str = ""


@dataclass(frozen=True)
class Chunk:
    """One piece of a changed file, ready to send."""

    path: str
    offset: int
    data: bytes
    last: bool


@dataclass
class _SentFile:
    """What groom already holds of one file."""

    mtime_ns: int
    size: int
    digest: str


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _prefix_digest(path: Path, length: int) -> str:
    digest = hashlib.sha256()
    left = length
    with path.open("rb") as source:
        while left > 0 and (block := source.read(min(left, CHUNK_BYTES))):
            digest.update(block)
            left -= len(block)
    return digest.hexdigest()


@dataclass
class HeldRun:
    """One run the worker started and has not finished handing over."""

    folder: Path
    record: RunRecord
    process: subprocess.Popen[str] | None = None
    sent: dict[str, _SentFile] = field(default_factory=dict)

    @property
    def run_dir(self) -> Path:
        name = f"{self.record.workflow}-{self.record.run_id}"
        return Path(self.record.launch_dir).resolve() / ".agents" / "runs" / name

    def over(self) -> bool:
        """Whether the run's process ended, read from its receipt or from its process id."""
        if self.process is not None and self.process.poll() is not None:
            return True
        if (self.folder / _RECEIPT).exists():
            return True
        pid = self.record.pid
        return not procs.alive(pid) or pid_start_token(pid) != self.record.start_token

    def ending(self) -> tuple[int | None, float]:
        """The run's exit code, None when nothing recorded it, and when it ended."""
        code, ended_at = read_receipt(self.folder / _RECEIPT)
        if code is None and self.process is not None:
            code = self.process.poll()
        return code, ended_at if ended_at is not None else time.time()

    def interrupt(self) -> None:
        """Send the run Ctrl-C, unless it already ended."""
        if not self.over():
            procs.interrupt_group(self.record.pid)

    def telemetry(self) -> list[Path]:
        """The exports not handed over yet, oldest first."""
        return sorted(path for path in (self.folder / _TELEMETRY).iterdir() if not path.name.startswith("."))

    def changed(self) -> list[tuple[str, Path]]:
        """The run's files that differ from what groom holds, as their path in the run folder and on disk."""
        found = [(CONSOLE, self.folder / CONSOLE)]
        for root, _dirs, names in os.walk(self.run_dir):
            for name in sorted(names):
                path = Path(root) / name
                if name not in _UNSENT_NAMES:
                    found.append((path.relative_to(self.run_dir).as_posix(), path))
        return [(name, path) for name, path in found if self._differs(name, path)]

    def _differs(self, name: str, path: Path) -> bool:
        try:
            now = path.lstat()
        except OSError:
            return False
        if not stat.S_ISREG(now.st_mode):
            return False
        known = self.sent.get(name)
        return known is None or (known.mtime_ns, known.size) != (now.st_mtime_ns, now.st_size)

    def chunks(self, name: str, path: Path) -> Iterator[Chunk]:
        """The pieces that bring groom's copy up to date, only the tail when the file grew. Taking the last one marks the file as sent."""
        with path.open("rb") as source:
            now = os.fstat(source.fileno())
            known = self.sent.get(name)
            offset = 0
            if known is not None and known.size <= now.st_size and _prefix_digest(path, known.size) == known.digest:
                offset = known.size
            digest = hashlib.sha256()
            left = offset
            while left > 0 and (block := source.read(min(left, CHUNK_BYTES))):
                digest.update(block)
                left -= len(block)
            while True:
                data = source.read(min(CHUNK_BYTES, max(now.st_size - offset, 0)))
                digest.update(data)
                last = offset + len(data) >= now.st_size or not data
                yield Chunk(name, offset, data, last)
                offset += len(data)
                if last:
                    break
        self.sent[name] = _SentFile(now.st_mtime_ns, now.st_size, digest.hexdigest())


class Spool:
    """The folder that holds a worker's runs."""

    def __init__(self, root: Path) -> None:
        self._runs = root / "runs"
        self._port_file = root / "port"
        self._runs.mkdir(parents=True, exist_ok=True)
        self.held: dict[str, HeldRun] = {}
        self._sinks: dict[str, Path] = {}
        for folder in sorted(self._runs.iterdir()):
            record = _read_record(folder)
            if record is not None:
                self.held[record.run_id] = HeldRun(folder, record)
                self._sinks[record.run_id] = folder / _TELEMETRY

    @property
    def port(self) -> int:
        """The telemetry port the held runs were given, 0 when none was chosen yet."""
        try:
            return int(self._port_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0

    def keep_port(self, port: int) -> None:
        _write_atomic(self._port_file, str(port).encode())

    def start(
        self, record: RunRecord, command: str, flow: str, params: dict[str, Any], endpoint: str
    ) -> HeldRun:
        """Start the run in its own session, writing its record before and after so a crash between leaves a trace."""
        folder = self._runs / record.run_id
        shutil.rmtree(folder, ignore_errors=True)
        sink = folder / _TELEMETRY
        sink.mkdir(parents=True)
        _write_record(folder, record)
        self._sinks[record.run_id] = sink
        try:
            with (folder / CONSOLE).open("wb") as console:
                process = launch_run(
                    record.run_id,
                    command,
                    flow,
                    record.launch_dir,
                    params,
                    receipt=folder / _RECEIPT,
                    output=console,
                    env={**os.environ, "OTEL_EXPORTER_OTLP_ENDPOINT": endpoint},
                )
        except Exception:
            self._sinks.pop(record.run_id, None)
            shutil.rmtree(folder, ignore_errors=True)
            raise
        started = replace(record, pid=process.pid, start_token=pid_start_token(process.pid))
        _write_record(folder, started)
        run = HeldRun(folder, started, process)
        self.held[record.run_id] = run
        return run

    def keep_telemetry(self, run_id: str, signal: Signal, body: bytes) -> bool:
        """Keep one OTLP export for a run whose spool is open, returning False when the run is unknown."""
        sink = self._sinks.get(run_id)
        if sink is None:
            return False
        _write_atomic(sink / f"{time.time_ns():020d}.{signal}", body)
        return True

    def forget(self, run: HeldRun) -> None:
        """Drop a run groom has all of, or no longer follows."""
        if self.held.get(run.record.run_id) is run:
            del self.held[run.record.run_id]
            self._sinks.pop(run.record.run_id, None)
            shutil.rmtree(run.folder, ignore_errors=True)


def _write_record(folder: Path, record: RunRecord) -> None:
    _write_atomic(folder / _RECORD, json.dumps(asdict(record)).encode())


def _read_record(folder: Path) -> RunRecord | None:
    try:
        return RunRecord(**json.loads((folder / _RECORD).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return None
