"""Fills unwritten credential columns of a store place by calling the stack's `signs_in` program."""
from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable, Collection
from typing import TYPE_CHECKING, Any

from ostler.layered.links import root
from ostler.layered.play.companies import columns
from ostler.layered.play.draws import Draws, Unsaid

if TYPE_CHECKING:
    from ostler.layered.play.calling import Came

TTL_SECONDS = 1800.0


class Signer:
    """Caches values returned by the `signs_in` program per row fingerprint until the row changes or the cache ages out."""

    def __init__(self, program: Callable[[str], Came], *, ttl: float = TTL_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self.program = program
        self.ttl = ttl
        self.clock = clock
        self.filled: dict[type, set[str]] = defaultdict(set)
        self.cache: dict[tuple[type, str], tuple[float, dict[str, Any]]] = {}

    def invalidate(self, place: type, rows: list[dict[str, Any]], written: Collection[str] = frozenset()) -> None:
        cols = self.filled.get(place)
        if not cols:
            return
        for row in rows:
            for col in cols:
                if col not in written:
                    row[col] = None

    def fill(self, tables: dict[type, list[dict[str, Any]]], draws: Draws, field: Any) -> None:
        now = self.clock()
        pending: list[tuple[type, dict[str, Any], dict[str, Any], tuple[type, str], dict[str, Any]]] = []
        for place, rows in tables.items():
            at = getattr(place, "at", None)
            if not rows or at is None or at.surface.name != "store":
                continue
            cols = columns(place)
            matching = [name for name, kept in cols.items() if root(kept.of[0]) is root(field)]
            if not matching:
                continue
            owned = self.filled[place]
            for row in rows:
                if not any(row.get(name) is None or name in owned for name in matching):
                    continue
                payload = {k: draws.own(v) for k, v in row.items() if k not in owned and v is not None}
                key = (place, json.dumps(payload, sort_keys=True, default=str))
                cached = self.cache.get(key)
                if cached is not None and now - cached[0] < self.ttl:
                    for col, value in cached[1].items():
                        if col in cols and (row.get(col) is None or col in owned):
                            row[col] = value
                    continue
                pending.append((place, cols, row, key, payload))
        if not pending:
            return
        text = "".join(json.dumps(payload, default=str) + "\n" for _, _, _, _, payload in pending)
        came = self.program(text)
        if came.code:
            raise Unsaid(f"signing in: the program ended with {came.code}, {came.err.strip()[-300:]}")
        lines = [line for line in came.out.splitlines() if line.strip()]
        if len(lines) != len(pending):
            raise Unsaid(f"signing in: the program gave {len(lines)} lines for {len(pending)} rows")
        now = self.clock()
        for (place, cols, row, key, _), line in zip(pending, lines, strict=True):
            try:
                returned = json.loads(line)
            except ValueError as bad:
                raise Unsaid(f"signing in: the program gave non-JSON {line!r}") from bad
            if not isinstance(returned, dict):
                raise Unsaid(f"signing in: the program gave {type(returned).__name__} instead of a JSON object")
            owned = self.filled[place]
            updates = {k: val for k, val in returned.items() if k in cols and val is not None and (row.get(k) is None or k in owned)}
            owned.update(updates)
            row.update(updates)
            self.cache[key] = (now, updates)
