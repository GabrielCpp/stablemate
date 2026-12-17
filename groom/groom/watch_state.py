"""Thread-safe bounded update queue used by ``groom channel`` to buffer frames between ``await_update`` calls."""

from __future__ import annotations

import collections
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_QUEUED_UPDATES = 200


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
    ) -> list[Update]:
        deadline = time.monotonic() + timeout_s
        with self._cond:
            while True:
                batch = self._pop_matching(run_id)
                if batch or self._closed or not has_watches():
                    return batch
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return []
                self._cond.wait(timeout=remaining)
