"""History's list with what each run worked on, and the ended runs its window leaves out."""

from __future__ import annotations

from typing import Any

from groom import history, run_labels


def listing(alive: set[str], now: float | None = None, archives: bool = False) -> dict[str, Any]:
    """:func:`groom.history.listing` with every run's labels and places. ``older`` holds the ended runs outside the window, so a search can say that they match."""
    found = history.listing(alive, now, archives)
    listed = {item["run_id"] for item in found["runs"]}
    everything = [] if archives else history.listing(alive, now, archives=True)["runs"]
    older = [item for item in everything if item["run_id"] not in listed]
    worked = run_labels.by_run([item["run_id"] for item in [*found["runs"], *older]])
    for item in [*found["runs"], *older]:
        item.update(worked[item["run_id"]])
    return {**found, "older": older}
