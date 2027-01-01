"""One command run to its end, with what it printed."""

from __future__ import annotations

import json
import secrets
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ostler.servicebook.templates import StackError


@dataclass
class Ran:
    code: int
    out: str
    err: str


def run(command: Sequence[str], *, timeout: float = 120, text: str | None = None) -> Ran:
    done = subprocess.run(command, input=text, capture_output=True, text=True, errors="surrogateescape", timeout=timeout, check=False)
    return Ran(done.returncode, done.stdout, done.stderr)


def start_exec_container(
    project: str, network: str, name: str, told: Mapping[str, Any], image: str, timeout: float,
) -> tuple[str, tuple[str, ...]] | None:
    container = f"{project}-{name}-exec-{secrets.token_hex(4)}"
    start = ["docker", "run", "--detach", "--network", network, "--name", container]
    for volume in told.get("volumes") or ():
        start += ["--volume", volume]
    start += ["--entrypoint", "sh", image, "-c", "trap 'exit 0' TERM; while :; do sleep 60; done"]
    try:
        started = run(start, timeout=timeout)
    except subprocess.TimeoutExpired as late:
        run(["docker", "rm", "-f", "-v", container])
        raise StackError(f"{name} had not started after {timeout} seconds") from late
    if not started or started.code:
        run(["docker", "rm", "-f", "-v", container])
        return None
    opens = told.get("entrypoint") or ()
    if opens:
        entry = tuple(shlex.split(opens) if isinstance(opens, str) else opens)
    else:
        inspected = run(["docker", "image", "inspect", "--format", "{{json .Config.Entrypoint}}", image])
        parsed = json.loads(inspected.out) if inspected and not inspected.code and inspected.out.strip() else None
        entry = tuple(parsed) if isinstance(parsed, list) else ()
    return (container, entry)


def exec_in_container(
    container: str, entry: tuple[str, ...], words: Sequence[str], settings: Mapping[str, str], *, timeout: float, text: str = "",
) -> Ran:
    command = ["docker", "exec", *(["--interactive"] if text else [])]
    for key, value in settings.items():
        command += ["--env", f"{key}={value}"]
    command += [container, *entry, *words]
    return run(command, timeout=timeout, text=text or None)


def program_command(
    project: str, network: str, name: str, told: Mapping[str, Any], image: str,
    words: Sequence[str], settings: Mapping[str, str], *, label: str,
) -> list[str]:
    command = ["docker", "run", "--network", network, "--name", f"{project}-{name}-run-{label}"]
    for volume in told.get("volumes") or ():
        command += ["--volume", volume]
    for key, value in settings.items():
        command += ["--env", f"{key}={value}"]
    opens = told.get("entrypoint") or ()
    first, *rest = shlex.split(opens) if isinstance(opens, str) else [*opens] or [""]
    return [*command, *(("--entrypoint", first) if first else ()), image, *rest, *words]


def run_open_container(container: str, command: Sequence[str], *, seconds: float) -> Ran | None:
    run([*command[:2], "--detach", *command[2:]])
    try:
        code = run(["docker", "wait", container], timeout=seconds).out.strip()
        told = run(["docker", "logs", container])
        return Ran(int(code), told.out, told.err)
    except subprocess.TimeoutExpired:
        return None
    finally:
        run(["docker", "rm", "-f", "-v", container])
