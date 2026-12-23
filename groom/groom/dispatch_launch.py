"""Start the process of a dispatched run, and read the receipt it leaves when it ends."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import IO, Any

from workhorse.catalog import encode_param_flags
from workhorse.config_run import AgentResilience
from workhorse.runner.process import ProcessSupervisor


def read_receipt(path: Path) -> tuple[int | None, float | None]:
    """The exit code and end time a run's wrapper wrote, None for each it did not."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(payload, dict):
        return None, None
    raw_code = payload.get("exit_code")
    raw_ended = payload.get("ended_at")
    code = raw_code if isinstance(raw_code, int) and not isinstance(raw_code, bool) else None
    ended_at = (
        float(raw_ended)
        if isinstance(raw_ended, int | float) and not isinstance(raw_ended, bool)
        else None
    )
    return code, ended_at


def launch_run(
    item_id: str,
    command: str,
    flow: str,
    launch_dir: str,
    params: dict[str, Any],
    *,
    receipt: Path,
    output: IO[bytes] | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.Popen[str]:
    """Spawn ``<command> run [<flow>] <typed-flags> --run-id <item_id>`` in ``launch_dir``, inside a co-grouped receipt wrapper so its exit code survives a restart of whoever launched it."""
    argv = [sys.executable, "-m", "groom.dispatch_runner", str(receipt), command, "run"]
    if flow and flow != "default":
        argv.append(flow)
    argv.extend(encode_param_flags((), params))
    argv.extend(["--run-id", item_id])
    supervisor = ProcessSupervisor()
    return supervisor.spawn(
        argv,
        f"dispatch:{item_id}",
        resilience=AgentResilience(),
        cwd=launch_dir or None,
        stdin=subprocess.DEVNULL,
        stdout=output or subprocess.DEVNULL,
        stderr=output or subprocess.DEVNULL,
        env=env,
        start_new_session=True,
        text=True,
    )
