"""What a run recorded at launch, and the line that resumes it."""

from __future__ import annotations

import shlex
from pathlib import Path

from workhorse.records import LaunchRecord, parse_launch_record

from groom import docker_io, state

LAUNCH_FILE = "launch.json"

RUNS_MOUNT = "/runs/"


def command_of(launch: LaunchRecord | None) -> str:
    """The recorded resume argv as one shell line that works from any folder: a `cd` into the recorded cwd, when there is one, then the argv."""
    if launch is None or not launch.resume_argv:
        return ""
    argv = shlex.join(launch.resume_argv)
    return f"cd {shlex.quote(launch.cwd)} && {argv}" if launch.cwd else argv


def record_of(run_id: str, run_dir: str) -> LaunchRecord | None:
    """What the run recorded at launch: from its folder for a native run, and from the runs volume of its container while the volume exists."""
    text: str | None = None
    if run_dir and Path(run_dir).is_dir():
        try:
            text = (Path(run_dir) / LAUNCH_FILE).read_text()
        except OSError:
            return None
    elif run_dir.startswith(RUNS_MOUNT):
        container = next((one for one in state.WORKFLOWS.values() if one.run_id == run_id and one.runs_volume), None)
        if container is not None:
            text = docker_io.read_file(container.runs_volume, f"{run_dir.removeprefix(RUNS_MOUNT).strip('/')}/{LAUNCH_FILE}")
    if not text:
        return None
    try:
        return parse_launch_record(text)
    except ValueError:
        return None
