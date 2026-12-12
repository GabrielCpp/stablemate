"""A run is live only while its recorded process runs and showed activity within two minutes."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from _stacked import _beat

from workhorse_workflows.coder.run_branch import base_branch


def _ended_pid() -> int:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def test_a_fresh_checkpoint_of_an_ended_process_is_not_live(tmp_path: Path) -> None:
    _beat(tmp_path / "run", pid=_ended_pid(), age=5)

    assert not base_branch.live(tmp_path / "run")


def test_a_fresh_checkpoint_of_a_running_process_is_live(tmp_path: Path) -> None:
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        _beat(tmp_path / "run", pid=holder.pid, age=5)

        assert base_branch.live(tmp_path / "run")
    finally:
        holder.kill()
        holder.wait()


def test_a_running_process_silent_for_three_minutes_is_not_live(tmp_path: Path) -> None:
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        _beat(tmp_path / "run", pid=holder.pid, age=180)

        assert not base_branch.live(tmp_path / "run")
    finally:
        holder.kill()
        holder.wait()


def test_this_process_is_not_a_live_run(tmp_path: Path) -> None:
    _beat(tmp_path / "run", pid=os.getpid(), age=1)

    assert not base_branch.live(tmp_path / "run")
