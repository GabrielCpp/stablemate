"""The `groom dispatch` verbs: one HTTP round trip each to the running `groom serve`."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _request(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """One round trip to `/api/dispatch/*`: the queues live in the server's database and drain loop, not in this process."""
    from groom.cli import _serve_url

    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(  # noqa: S310 - local http url
        f"{_serve_url()}/api/dispatch/{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)
    except (urllib.error.URLError, TimeoutError) as exc:
        print(
            f"groom serve is not reachable at {_serve_url()} ({exc}).\n"
            "  Dispatch runs through the running server: start it\n"
            "  with `groom serve`, or point GROOM_URL at where it listens.",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc


def _refused(result: dict[str, Any], fallback: str) -> SystemExit:
    print(f"error: {result.get('error', fallback)}", file=sys.stderr)
    return SystemExit(1)


def queues(as_json: bool = False) -> None:
    """List every installed workflow, its concurrency, and how many items are running."""
    _, result = _request("GET", "queues")
    rows = result.get("queues", [])
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("no workflows installed.")
        return
    header = f"{'workflow':<24}{'running':>9}{'/':1}{'cap':<6}{'pending':>8}  command"
    lines = [header, "-" * len(header)]
    for row in rows:
        lines.append(
            f"{row['name']:<24}{row['running']:>9}{'/':1}{row['concurrency']:<6}"
            f"{row['pending']:>8}  {row['command']}"
        )
    print("\n".join(lines))


def enqueue(queue: str, params: str = "{}", launch_dir: str = "", as_json: bool = False) -> None:
    """Enqueue one run of an installed workflow, started in `launch_dir` (the current directory by default)."""
    try:
        parsed = json.loads(params)
    except json.JSONDecodeError as exc:
        print(f"--params is not valid JSON: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    body = {"params": parsed, "launch_dir": launch_dir or os.getcwd()}
    _, result = _request("POST", f"{queue}/items", body)
    if not result.get("ok"):
        raise _refused(result, "enqueue failed")
    item_id = result["item"]["item_id"]
    run_id = result.get("run_id") or item_id
    if as_json:
        print(json.dumps({"item_id": item_id, "run_id": run_id, "workflow": queue}, indent=2))
        return
    print(f"enqueued {item_id} onto {queue}, run {run_id}")


def _format_items(rows: list[dict]) -> str:
    if not rows:
        return "no items on this workflow."
    header = f"{'item':<14}{'state':<16}{'pid':>8}{'exit':>6}  params"
    lines = [header, "-" * len(header)]
    for row in rows:
        lines.append(
            f"{row['item_id']:<14}{row.get('state') or row['status']:<16}"
            f"{(row.get('pid') or '-'):>8}{(row.get('exit_code') if row.get('exit_code') is not None else '-'):>6}"
            f"  {row.get('params') or {}}"
        )
    return "\n".join(lines)


def items(queue: str, as_json: bool = False) -> None:
    """List a workflow's items, newest first, each with its run's state."""
    _, result = _request("GET", f"{queue}/items")
    rows = result.get("items", [])
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    print(_format_items(rows))


def cancel(queue: str, item: str) -> None:
    """Delete a still-pending item before it ever spawns."""
    status, result = _request("DELETE", f"{queue}/items/{item}")
    if status == 404:
        raise _refused(result, f"no such item on {queue}: {item}")
    if result.get("ok"):
        print(f"cancelled {item}")
    else:
        print(f"{item} was not pending (already running or already terminal)")


def stop(queue: str, item: str) -> None:
    """Send a running item Ctrl-C; its run records the interruption."""
    status, result = _request("POST", f"{queue}/items/{item}/stop")
    if status == 404:
        raise _refused(result, f"no such item on {queue}: {item}")
    if result.get("ok"):
        print(f"stopped {item}")
    else:
        print(f"{item} was not running")
