"""Finished steps that carry workflow labels and the checkouts they worked in."""
from __future__ import annotations

import json

MARK = "workhorse.label."


def checkout(path: str, branch: str, head: str, role: str = "add_dir", origin: str = "") -> dict:
    return {"path": path, "branch": branch, "head": head, "role": role, "origin": origin}


def step(
    run: str,
    labels: dict[str, str] | None = None,
    *,
    at: float = 1000.0,
    workflow: str = "sorter",
    before: list[dict] | None = None,
    after: list[dict] | None = None,
    run_dir: str = "",
) -> dict:
    attrs: dict[str, object] = {f"{MARK}{key}": value for key, value in (labels or {}).items()}
    if before is not None:
        attrs["workhorse.repositories.start"] = json.dumps(before)
        attrs["workhorse.repositories.end"] = json.dumps(after if after is not None else before)
    return {
        "span_id": f"{run}-{at}", "trace_id": "t", "run_id": run, "workflow": workflow,
        "run_dir": run_dir or f"/work/runs/{run}", "node": "sort", "name": "sort",
        "start_ts": at, "end_ts": at + 5, "status": "OK", "attrs": attrs,
    }


HOME = "/work/acme"
TREE = "/work/worktrees/acme-epic-A-1"


def worked(run: str, labels: dict[str, str], at: float = 1000.0, workflow: str = "sorter") -> dict:
    """A step that committed on its own worktree's branch while it ran from the main checkout."""
    cwd = checkout(HOME, "main", "m1", role="cwd")
    return step(
        run,
        labels,
        before=[cwd, checkout(TREE, "epic/A-1", "c1", origin="git@example.com:org/acme.git")],
        after=[cwd, checkout(TREE, "epic/A-1", "c2", origin="git@example.com:org/acme.git")],
        at=at,
        workflow=workflow,
    )
