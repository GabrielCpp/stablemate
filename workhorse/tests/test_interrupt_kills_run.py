"""A signalled run records its interruption and kills every process group it started."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from workhorse import pgids
from workhorse.records import parse_run_record

_RUN = """
import json, sys, time
from pathlib import Path
from workhorse import job
from workhorse.config_run import AgentResilience
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.run import RunInvocation, run_pyflow
from workhorse.pyflow.transitions import Done, Transition
from workhorse.pyflow.workflow import Workflow
from workhorse.runner.process import stream_subprocess

runs = Path(sys.argv[1])

class Sleeper(Workflow):
    def start(self) -> Transition:
        jobdir = runs / "job"
        jobdir.mkdir()
        job.submit(
            {"command": [sys.executable, "-c", "import time; time.sleep(60)"],
             "min_containment": "advisory", "sample_s": 0.05},
            job_dir=jobdir,
        )
        child = jobdir / job.CHILD_NAME
        while not child.exists():
            time.sleep(0.02)
        job_pid = json.loads(child.read_text())["pid"]
        handle = json.loads((jobdir / job.HANDLE_NAME).read_text())

        def on_line(line: str) -> None:
            print("READY", line.strip(), job_pid, handle["pid"], flush=True)

        stream_subprocess(
            [sys.executable, "-u", "-c", "import os, time; print(os.getpid()); time.sleep(60)"],
            "agent", timeout=120, on_line=on_line, resilience=AgentResilience(),
        )
        return Done(None)

class Here(Registry):
    def directory(self) -> Path:
        return runs

registry = Here("sleeper")
registry.add_flows(main=Sleeper)
registry.entry = Sleeper
run_pyflow(RunInvocation(registry=registry, runs_dir=runs, run_id="t"))
"""


def _alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_signalled_run_kills_every_group_it_started_and_ends_interrupted(
    tmp_path: Path, sig: signal.Signals
) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    run = subprocess.Popen(
        [sys.executable, "-c", _RUN, str(runs)],
        stdout=subprocess.PIPE, text=True, cwd=tmp_path, start_new_session=True,
    )
    try:
        assert run.stdout is not None
        ready = next(line.split() for line in run.stdout if line.startswith("READY"))
        agent_pid, job_pid, supervisor_pid = (int(part) for part in ready[1:])
        registry = runs / "sleeper-t" / pgids.FILE
        assert pgids.owned(registry) >= {agent_pid, job_pid, supervisor_pid}

        run.send_signal(sig)
        assert run.wait(timeout=60) == 130
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and any(_alive(p) for p in (agent_pid, job_pid, supervisor_pid)):
            time.sleep(0.02)
        assert [p for p in (agent_pid, job_pid, supervisor_pid) if _alive(p)] == []
    finally:
        if run.poll() is None:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
        if run.stdout is not None:
            run.stdout.close()

    run_dir = runs / "sleeper-t"
    last = json.loads((run_dir / "events.jsonl").read_text().splitlines()[-1])
    assert last["phase"] == "interrupted"
    assert last["error"] == ("ctrl-c" if sig == signal.SIGINT else sig.name)
    record = parse_run_record((run_dir / "run.json").read_text())
    assert record.interrupted_at
    assert record.terminal is None
    assert record.pid == run.pid


_ORPHAN_RUN = """
import sys, time
from pathlib import Path
from workhorse.config_run import AgentResilience
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.run import RunInvocation, run_pyflow
from workhorse.pyflow.transitions import Done, Transition
from workhorse.pyflow.workflow import Workflow
from workhorse.runner.process import stream_subprocess

runs = Path(sys.argv[1])
AGENT = (
    "import subprocess, sys;"
    "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],"
    " stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL);"
    "print(p.pid, flush=True)"
)

class Orphaner(Workflow):
    def start(self) -> Transition:
        seen = []
        stream_subprocess(
            [sys.executable, "-u", "-c", AGENT],
            "agent", timeout=120, on_line=seen.append, resilience=AgentResilience(),
        )
        print("READY", seen[0].strip(), flush=True)
        time.sleep(60)
        return Done(None)

class Here(Registry):
    def directory(self) -> Path:
        return runs

registry = Here("orphaner")
registry.add_flows(main=Orphaner)
registry.entry = Orphaner
run_pyflow(RunInvocation(registry=registry, runs_dir=runs, run_id="t"))
"""


def test_a_signalled_run_kills_a_grandchild_that_outlived_its_agent(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    run = subprocess.Popen(
        [sys.executable, "-c", _ORPHAN_RUN, str(runs)],
        stdout=subprocess.PIPE, text=True, cwd=tmp_path, start_new_session=True,
    )
    try:
        assert run.stdout is not None
        grandchild = int(next(line.split()[1] for line in run.stdout if line.startswith("READY")))
        assert _alive(grandchild)

        run.send_signal(signal.SIGINT)
        assert run.wait(timeout=60) == 130
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and _alive(grandchild):
            time.sleep(0.02)
        assert not _alive(grandchild)
    finally:
        if run.poll() is None:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
        if run.stdout is not None:
            run.stdout.close()
