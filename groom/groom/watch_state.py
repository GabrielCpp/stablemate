"""Per-process watch state and thread-safe update queue shared by ``groom channel`` and the watch guard hook."""

from __future__ import annotations

import collections
import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_QUEUED_UPDATES = 200


def default_state_dir() -> Path:
    return Path.home() / ".cache" / "groom" / "watches"


def detect_claude_push_channel() -> bool:
    """True when an ancestor process was launched with Claude Code's dev-channels flag."""
    pid = os.getppid()
    seen: set[int] = set()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        proc = Path("/proc") / str(pid)
        try:
            cmdline = (proc / "cmdline").read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            return False
        if "--dangerously-load-development-channels" in cmdline:
            return True
        try:
            stat_text = (proc / "stat").read_text(encoding="utf-8", errors="ignore")
            after_comm = stat_text.rsplit(")", 1)[1].split()
            pid = int(after_comm[1])
        except (OSError, IndexError, ValueError):
            return False
    return False


@dataclass(frozen=True)
class Update:
    """One buffered event, inbox item, digest or connection notice for a watched run."""

    content: str
    meta: dict[str, str]

    def format_block(self) -> str:
        attrs = " ".join(f"{k}={v}" for k, v in self.meta.items() if v)
        header = f"[groom {attrs}]" if attrs else "[groom]"
        return f"{header}\n{self.content}"


class UpdateQueue:
    """Bounded FIFO queue of watched-run updates with condition-based waiting and clean shutdown."""

    def __init__(self, *, maxlen: int = MAX_QUEUED_UPDATES) -> None:
        self._items: collections.deque[Update] = collections.deque(maxlen=maxlen)
        self._cond = threading.Condition()
        self._closed = False
        self._in_flight = 0

    @property
    def in_flight(self) -> int:
        with self._cond:
            return self._in_flight

    def push(self, content: str, meta: dict[str, str]) -> None:
        with self._cond:
            self._items.append(Update(content=content, meta=dict(meta)))
            self._cond.notify_all()

    def notify_change(self) -> None:
        with self._cond:
            self._cond.notify_all()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def _pop_matching(self, run_id: str | None) -> list[Update]:
        if not run_id:
            drained = list(self._items)
            self._items.clear()
            return drained
        matched: list[Update] = []
        kept: collections.deque[Update] = collections.deque(maxlen=self._items.maxlen)
        for item in self._items:
            if item.meta.get("run_id") == run_id:
                matched.append(item)
            else:
                kept.append(item)
        self._items = kept
        return matched

    def try_drain(self, run_id: str | None) -> list[Update]:
        with self._cond:
            return self._pop_matching(run_id)

    def wait_drain(
        self,
        *,
        run_id: str | None,
        timeout_s: float,
        has_watches: Callable[[], bool],
        on_flight_change: Callable[[int], None],
    ) -> list[Update]:
        deadline = time.monotonic() + timeout_s
        with self._cond:
            self._in_flight += 1
            count = self._in_flight
        on_flight_change(count)
        try:
            with self._cond:
                while True:
                    batch = self._pop_matching(run_id)
                    if batch or self._closed or not has_watches():
                        return batch
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return []
                    self._cond.wait(timeout=remaining)
        finally:
            with self._cond:
                self._in_flight -= 1
                count = self._in_flight
            on_flight_change(count)


class WatchStateStore:
    """Writes one small JSON state file per ``groom channel`` process so the Stop guard sees active watches."""

    def __init__(
        self,
        *,
        directory: Path | None = None,
        cwd: str | None = None,
        push_channel: bool | None = None,
    ) -> None:
        self._dir = directory if directory is not None else default_state_dir()
        self._cwd = cwd if cwd is not None else os.getcwd()
        self._push_channel = detect_claude_push_channel() if push_channel is None else push_channel
        self._path = self._dir / f"{os.getpid()}.json"
        self._lock = threading.Lock()
        self._runs: dict[str, dict[str, Any]] = {}
        self._in_flight = 0

    @property
    def path(self) -> Path:
        return self._path

    def start_watch(self, run: str) -> None:
        with self._lock:
            self._runs[run] = {"ended": False}
            self._write_locked()

    def stop_watch(self, run: str) -> None:
        with self._lock:
            self._runs.pop(run, None)
            self._write_locked()

    def mark_ended(self, run: str) -> None:
        with self._lock:
            if run in self._runs:
                self._runs[run]["ended"] = True
                self._write_locked()

    def set_in_flight(self, count: int) -> None:
        with self._lock:
            self._in_flight = max(count, 0)
            if self._runs:
                self._write_locked()

    def close(self) -> None:
        with self._lock:
            self._runs.clear()
            self._in_flight = 0
            try:
                self._path.unlink()
            except OSError:
                pass

    def _write_locked(self) -> None:
        if not self._runs:
            try:
                self._path.unlink()
            except OSError:
                pass
            return
        payload = {
            "pid": os.getpid(),
            "cwd": self._cwd,
            "push_channel": self._push_channel,
            "runs": {k: dict(v) for k, v in self._runs.items()},
            "in_flight": self._in_flight,
            "updated_at": time.time(),
        }
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, self._path)
        except OSError:
            pass
