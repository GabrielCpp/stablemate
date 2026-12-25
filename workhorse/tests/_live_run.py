"""A real run in its own process, for the tests that need a process, its signals and its socket."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from types import TracebackType
from typing import IO

from workhorse import pgids

DEADLINE_S = 60.0

FLOW = """
import json, subprocess, sys, time
from pathlib import Path
from workhorse import job
from workhorse.config_run import AgentResilience
from workhorse.pyflow import Continue, Done
from workhorse.pyflow.registry import Blueprint, Registry
from workhorse.pyflow.workflow import Workflow
from workhorse.runner.process import stream_subprocess

HERE = Path(__file__).parent
bp = Blueprint("live")
TREE = "sleep 300 & echo $!; wait"

def takes(name):
    path = HERE / f"{name}.takes"
    count = int(path.read_text()) + 1 if path.exists() else 1
    path.write_text(str(count))
    return count

def say(*words):
    print("READY", *words, flush=True)

@bp.node
def block(log):
    if takes("block") > 1:
        say("again")
        return "second take"
    folder = HERE / "job"
    job.submit({"command": ["sleep", "300"], "min_containment": "advisory"}, job_dir=folder)
    shell = subprocess.Popen(["sh", "-c", TREE], stdout=subprocess.PIPE, text=True)
    supervisor = json.loads((folder / job.HANDLE_NAME).read_text())["pid"]
    say(shell.pid, shell.stdout.readline().strip(), supervisor)
    return shell.wait()

@bp.node
def swallow(log):
    if takes("swallow") > 1:
        say("again")
        return "second take"
    say("trying")
    try:
        time.sleep(300)
    except BaseException:
        pass
    return "kept going"

@bp.node
def fail(log):
    if takes("fail") > 1:
        say("again")
        return "second take"
    say("trying")
    try:
        time.sleep(300)
    finally:
        raise RuntimeError("cleanup went wrong")

@bp.node
def short(log):
    say("short", takes("short"))

class Block(Workflow):
    def start(self):
        self.call(block)
        return Continue(None, self.after)
    def after(self):
        say("after", takes("after"))
        return Done(None)

class Parent(Workflow):
    def start(self):
        return Done(self.handoff(Block))

class Swallow(Workflow):
    def start(self):
        self.call(swallow)
        return Done(None)

class Fail(Workflow):
    def start(self):
        self.call(fail)
        return Done(None)

class Own(Workflow):
    def start(self):
        if takes("own") == 1:
            say("busy")
            while not (HERE / "go").exists():
                time.sleep(0.02)
        self.call(short)
        return Done(None)

class Turn(Workflow):
    def start(self):
        if takes("turn") > 1:
            say("again")
            return Done(None)
        program = "import os, sys, time; print(os.getpid()); sys.stdout.write('half a li'); sys.stdout.flush(); time.sleep(300)"
        stream_subprocess(
            [sys.executable, "-u", "-c", program], "agent", timeout=600,
            on_line=lambda line: say(line.strip()), resilience=AgentResilience(),
        )
        return Done(None)

FLOWS = {"block": Block, "parent": Parent, "swallow": Swallow, "fail": Fail, "own": Own, "turn": Turn}

class Here(Registry):
    def directory(self):
        return HERE

registry = Here("live")
registry.add_blueprints(bp)
registry.add_flows(main=FLOWS[(HERE / "flow").read_text()], child=Block)
registry.entry = FLOWS[(HERE / "flow").read_text()]
"""

LAUNCHER = """
import sys
from pathlib import Path
from live_flow import HERE, registry
from workhorse.pyflow.run import RunInvocation, run_pyflow

resumed = Path(sys.argv[sys.argv.index("--resume-run") + 1]) if "--resume-run" in sys.argv else None
sys.exit(run_pyflow(RunInvocation(registry=registry, runs_dir=HERE / "runs", run_id="t", resume_run_dir=resumed)))
"""


def alive(pid: int) -> bool:
    """Whether `pid` runs, a zombie not counting."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def gone(*pids: int) -> bool:
    """Whether every one of `pids` ends, waiting for it."""
    deadline = time.monotonic() + DEADLINE_S
    while any(alive(pid) for pid in pids):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


class LiveRun:
    """One run of the flow named, killed with everything it started when the block ends."""

    def __init__(self, folder: Path, flow: str) -> None:
        self.folder = folder
        self.run_dir = folder / "runs" / "live-t"
        (folder / "flow").write_text(flow)
        (folder / "live_flow.py").write_text(FLOW)
        script = folder / "live.py"
        script.write_text(LAUNCHER)
        self.said: list[str] = []
        self.owned: list[int] = []
        self.process = subprocess.Popen(
            [sys.executable, str(script)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=folder, start_new_session=True,
        )

    @property
    def _out(self) -> IO[str]:
        assert self.process.stdout is not None
        return self.process.stdout

    def ready(self) -> list[str]:
        """The words of the next thing the flow says, read as it says it."""
        for line in self._out:
            self.said.append(line)
            if line.startswith("READY"):
                words = line.split()[1:]
                self.owned += [int(word) for word in words if word.isdigit() and int(word) > 100]
                return words
        raise AssertionError("the run ended without a word:\n" + "".join(self.said))

    def ends(self) -> int:
        """The exit code, once the run is over."""
        self.said += list(self._out)
        return self.process.wait(timeout=DEADLINE_S)

    @property
    def log(self) -> str:
        return "".join(self.said)

    def __enter__(self) -> "LiveRun":
        return self

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, trace: TracebackType | None) -> None:
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGKILL)
        pgids.kill_all(self.run_dir / pgids.FILE)
        for pid in self.owned:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        self.process.wait()
        self._out.close()
