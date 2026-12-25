"""The churn limit: how many times a state may be entered before the operator is asked."""
from __future__ import annotations

import json
from collections.abc import Callable, Hashable
from functools import wraps
from pathlib import Path
from typing import Any

from workhorse.pyflow import Continue


COUNTS_FILE = "churn.json"


def _counts(run_dir: Path) -> dict[str, int]:
    path = run_dir / COUNTS_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _keep(run_dir: Path, counts: dict[str, int]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / COUNTS_FILE).write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def churn_detector(
    max: int,  # noqa: A002
    *,
    key: Callable[..., Hashable] | None = None,
    gate: str = "operator",
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Refuse to enter the state it decorates once `max` entries are spent, and enter `gate` with the question instead.

    An entry counts once the state returns, so a stop or a reload in the middle of it spends nothing.
    The counts live beside the checkpoint of the flow, so a stop keeps them and each handoff starts its own.
    With `key`, each value it returns from the state's own arguments has its own count.
    """

    def decorate(state: Callable[..., Any]) -> Callable[..., Any]:
        name: str = getattr(state, "__name__")  # noqa: B009

        @wraps(state)
        def guarded(self: Any, *args: Any, **kwargs: Any) -> Any:
            counted = str(key(*args, **kwargs)) if key else ""
            slot = f"{name}:{counted}"
            counts = _counts(self.run_dir)
            if counts.get(slot, 0) >= max:
                _keep(self.run_dir, counts | {slot: 0})
                scope = f" for {counted}" if key else ""
                entered = args[0] if args else next(iter(kwargs.values()), None)
                question = f"{name} was entered {max} times{scope} and still came back"
                return Continue(None, getattr(self, gate), question=question, state=name, value=entered).because("entered too many times")
            result = state(self, *args, **kwargs)
            counts = _counts(self.run_dir)
            _keep(self.run_dir, counts | {slot: counts.get(slot, 0) + 1})
            return result

        setattr(guarded, "churn_gate", gate)  # noqa: B010
        return guarded

    return decorate


__all__ = ["COUNTS_FILE", "churn_detector"]
