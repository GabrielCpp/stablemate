"""Worktree dispatch mode for queues started from groom."""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from groom import dispatch, store

WAIT_S = 30.0
FAKE_PROC_LIFETIME_S = 120.0

_FAKES: list[_FakeProc] = []


class _FakeProc:
    def __init__(self, pid: int = 5000, code: int = 0) -> None:
        self.pid = pid
        self.code = code
        self.done = threading.Event()
        _FAKES.append(self)

    def wait(self) -> int:
        self.done.wait(FAKE_PROC_LIFETIME_S)
        return self.code


def _write_config(tmp_path: Path, queues: dict[str, dict[str, Any]]) -> None:
    lines: list[str] = ["config_version = 2"]
    for name, opts in queues.items():
        lines.append(f"[groom.dispatch.{name}]")
        lines.append(f'command = "{opts["command"]}"')
        if "concurrency" in opts:
            lines.append(f"concurrency = {opts['concurrency']}")
        if "worktree" in opts:
            lines.append(f"worktree = {str(opts['worktree']).lower()}")
        for param in opts.get("params", []):
            lines.append(f"[[groom.dispatch.{name}.params]]")
            for key, value in param.items():
                if isinstance(value, bool):
                    lines.append(f"{key} = {str(value).lower()}")
                elif isinstance(value, list):
                    rendered = ", ".join(f'"{item}"' for item in value)
                    lines.append(f"{key} = [{rendered}]")
                else:
                    lines.append(f'{key} = "{value}"')
    (tmp_path / "config.toml").write_text("\n".join(lines) + "\n")


Configure = Callable[..., None]


@pytest.fixture
def dispatching(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Configure]:
    def _configure(**queues: dict[str, Any]) -> None:
        monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
        monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
        _write_config(tmp_path, queues)
        store.reset()
        dispatch.reset()

    yield _configure
    for _ in range(3):
        for proc in _FAKES:
            proc.done.set()
        _FAKES.clear()
        for thread in threading.enumerate():
            if thread.name.startswith("dispatch-own-"):
                thread.join(WAIT_S)
    store.reset()
    dispatch.reset()


def _await(predicate: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


def test_dispatch_defaults_to_worktree_and_honors_queue_and_param_overrides(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Queues started from groom pass `--worktree` by default unless configured or overridden otherwise, without leaking `worktree` into `--params`."""
    dispatching(
        isolated=dict(
            command="workhorse-loop-runner",
            concurrency=2,
            params=[dict(name="worktree", label="Worktree", type="select")],
        ),
        inplace=dict(
            command="workhorse-loop-runner",
            concurrency=2,
            worktree=False,
            params=[dict(name="worktree", label="Worktree", type="select")],
        ),
    )
    rows = {row["name"]: row for row in dispatch.queue_status()}
    assert rows["isolated"]["worktree"] is True
    assert rows["isolated"]["params"][0]["options"] == ["true", "false"]
    assert rows["isolated"]["params"][0]["default"] == "true"
    assert rows["inplace"]["worktree"] is False
    assert rows["inplace"]["params"][0]["default"] == "false"

    spawned: dict[str, list[str]] = {}
    procs: list[_FakeProc] = []

    class _FakeSupervisor:
        def spawn(self, argv: list[str], label: str, *_args: Any, **_kwargs: Any) -> _FakeProc:
            item_id = label.removeprefix("dispatch:")
            spawned[item_id] = list(argv)
            proc = _FakeProc(pid=500 + len(procs))
            procs.append(proc)
            return proc

    monkeypatch.setattr(dispatch, "ProcessSupervisor", _FakeSupervisor)

    default_wt = dispatch.enqueue("isolated", {"plan": "a"})["item_id"]
    opted_out = dispatch.enqueue("isolated", {"plan": "b", "worktree": "false"})["item_id"]
    default_inplace = dispatch.enqueue("inplace", {"plan": "c"})["item_id"]
    opted_in = dispatch.enqueue("inplace", {"plan": "d", "worktree": "true"})["item_id"]

    _await(lambda: len(spawned) == 4, "all four items to spawn")
    for proc in list(procs):
        proc.done.set()

    assert "--worktree" in spawned[default_wt]
    assert "--worktree" not in spawned[opted_out]
    assert "--worktree" not in spawned[default_inplace]
    assert "--worktree" in spawned[opted_in]
    for argv in spawned.values():
        payload = json.loads(argv[argv.index("--params") + 1])
        assert "worktree" not in payload
