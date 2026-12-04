"""A `device:` step's `undo:` command: read from the book, then run when the copy goes down."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from test_environments import FakeDocker, _repo, _set_device

from ostler.environments import commands, spec
from ostler.environments import device as device_mod
from ostler.environments.device import DEVICE_UNDO_FILE


def test_a_device_step_takes_an_undo_command(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    steps = [{"name": "proxy", "run": "set", "undo": "unset"}]
    _set_device(root, "web", steps)
    assert spec.load(root).books["web"].device == tuple(steps)


def test_a_device_step_with_a_non_string_undo_is_refused(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _set_device(root, "web", [{"name": "proxy", "run": "set", "undo": 3}])
    assert any("device step `proxy`: `undo` is not a string" in error for error in spec.load(root).errors)


def test_down_runs_the_recorded_undos_last_first_and_goes_on_past_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _repo(tmp_path)
    docker = FakeDocker()
    up = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    directory = Path(up.data["directory"])
    entries = [{"name": name, "run": f"undo {name}", "working-directory": str(tmp_path), "env": {"ANDROID_SERIAL": name}}
               for name in ("first", "second", "third")]
    (directory / DEVICE_UNDO_FILE).write_text(json.dumps(entries), encoding="utf-8")
    ran: list[tuple[list[str], Mapping[str, str]]] = []

    def shell(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        ran.append((argv, kwargs["env"]))
        if argv[2] == "undo second":
            raise subprocess.TimeoutExpired(argv, 60)
        return subprocess.CompletedProcess(argv, 1 if argv[2] == "undo third" else 0, "", "gone")

    monkeypatch.setattr(device_mod.subprocess, "run", shell)

    outcome = commands.cmd_down(root, copy_name="story-1", runner=docker)

    assert outcome.ok
    assert [argv for argv, _env in ran] == [["/bin/sh", "-c", f"undo {name}"] for name in ("third", "second", "first")]
    assert [env["ANDROID_SERIAL"] for _argv, env in ran] == ["third", "second", "first"]
    assert any("down" in call and "--volumes" in call for call in docker.calls)
    assert not directory.exists()


def test_down_deletes_the_undo_file_when_the_copy_is_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path)
    docker = FakeDocker()
    up = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    directory = Path(up.data["directory"])
    (directory / DEVICE_UNDO_FILE).write_text(json.dumps([]), encoding="utf-8")

    commands.cmd_down(root, copy_name="story-1", keep_data=True, runner=docker)

    assert not (directory / DEVICE_UNDO_FILE).exists()
