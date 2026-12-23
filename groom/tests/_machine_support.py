"""A groom link and a real worker in one test, with a workflow command the test holds open and releases."""
from __future__ import annotations

import asyncio
import contextlib
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import _catalog_support as cat
import pytest
from _dispatch_queue_support import WAIT_S, wait_for
from workhorse.runner.process import ProcessSupervisor

from groom import dispatch, dispatch_launch, dispatch_ledger, machine_mirror, machine_server, machines, store
from groom.machine_worker import Worker
from groom.otlp import ExportTraceServiceRequest

MACHINE = "bench"

_COMMAND = """#!{python}
import os, pathlib, sys, urllib.request
if sys.argv[1] == "catalog":
    raise SystemExit(2)
run_id = sys.argv[sys.argv.index("--run-id") + 1]
folder = pathlib.Path(".agents/runs") / f"hello-{{run_id}}"
(folder / "transcripts").mkdir(parents=True)
(folder / "transcripts" / "one.jsonl").write_text("first line\\n")
print("hello from", run_id, flush=True)
trace = pathlib.Path("trace.bin").read_bytes()
endpoint = os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] + "/v1/traces"
urllib.request.urlopen(urllib.request.Request(endpoint, trace, {{"Content-Type": "application/x-protobuf"}})).read()
try:
    code = int(open("gate").readline())
except KeyboardInterrupt:
    raise SystemExit(130)
with (folder / "transcripts" / "one.jsonl").open("a") as transcript:
    transcript.write("last line\\n")
raise SystemExit(code)
"""


def _trace(run_id: str, run_dir: Path) -> bytes:
    request = ExportTraceServiceRequest()
    resource = request.resource_spans.add()
    for key, value in {"run_id": run_id, "workflow": "hello", "run_dir": str(run_dir)}.items():
        attribute = resource.resource.attributes.add()
        attribute.key, attribute.value.string_value = key, value
    span = resource.scope_spans.add().spans.add()
    span.trace_id, span.span_id, span.name = b"a" * 16, b"b" * 8, "greet"
    span.start_time_unix_nano, span.end_time_unix_nano = 10**18, 10**18 + 1
    return request.SerializeToString()


class _Spawned:
    """The real supervisor, keeping each process so one that outlives its worker is still waited for."""

    def __init__(self) -> None:
        self.processes: list[subprocess.Popen[str]] = []

    def __call__(self) -> _Spawned:
        return self

    def spawn(self, *args: Any, **kwargs: Any) -> subprocess.Popen[str]:
        process = ProcessSupervisor().spawn(*args, **kwargs)
        self.processes.append(process)
        return process


class Bench:
    """The machine under test: its launch folder, and the worker that serves it."""

    def __init__(self, root: Path) -> None:
        self.job = root / "job"
        self.job.mkdir()
        os.mkfifo(self.job / "gate")
        self._gate = os.open(self.job / "gate", os.O_RDWR)
        self.root = root / "worker"
        self.token = ""
        self.port = 0

    def run_dir(self, run_id: str) -> Path:
        return self.job / ".agents" / "runs" / f"hello-{run_id}"

    def mirror(self, run_id: str) -> Path:
        return machine_mirror.mirror_dir(MACHINE, "hello", run_id)

    def enqueue(self, run_id: str) -> dict[str, Any]:
        (self.job / "trace.bin").write_bytes(_trace(run_id, self.run_dir(run_id)))
        return dispatch.enqueue("hello", {}, str(self.job), run_id, MACHINE)

    def release(self, code: int = 0) -> None:
        """Let the held run end with this exit code, now or when it reaches its gate."""
        os.write(self._gate, f"{code}\n".encode())

    def close(self) -> None:
        os.close(self._gate)

    @contextlib.asynccontextmanager
    async def groom(self) -> AsyncIterator[None]:
        self.port = await machine_server.open_link(self.port)
        try:
            yield
        finally:
            await machine_server.close_link()

    @contextlib.asynccontextmanager
    async def worker(self) -> AsyncIterator[None]:
        worker = Worker(MACHINE, f"ws://127.0.0.1:{self.port}", self.token, self.root)
        serving = asyncio.create_task(worker.run())
        try:
            yield
        finally:
            serving.cancel()
            await asyncio.gather(serving, return_exceptions=True)
            worker.close()


async def until(predicate: Callable[[], bool], what: str) -> None:
    await asyncio.to_thread(wait_for, predicate, what)


def item(run_id: str) -> dict[str, Any]:
    row = dispatch_ledger.dispatch_get(run_id)
    assert row is not None
    return row


def is_in(run_id: str, *states: str) -> Callable[[], bool]:
    return lambda: item(run_id)["status"] in states and (item(run_id)["pid"] is not None or "running" not in states)


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Bench]:
    """A registered machine whose one workflow is ``hello``, not yet connected."""
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
    spawned = _Spawned()
    monkeypatch.setattr(dispatch_launch, "ProcessSupervisor", spawned)
    command = tmp_path / "workhorse-hello"
    command.write_text(_COMMAND.format(python=sys.executable))
    command.chmod(0o755)
    cat.install(monkeypatch, cat.entry("hello", command=str(command)))
    store.reset()
    dispatch.reset()
    machine = Bench(tmp_path)
    machine.token = machines.add(MACHINE)
    yield machine
    machine.close()
    for process in spawned.processes:
        process.wait(WAIT_S)
    store.reset()
    dispatch.reset()
