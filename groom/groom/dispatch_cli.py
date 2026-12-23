"""The `groom dispatch` verbs: HTTP round trips to the running `groom serve` with dynamic typed workflow flags."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

from workhorse.catalog import CatalogParam, add_param_arguments, extract_param_values

_RESERVED_ENQUEUE_DESTS = frozenset({"dir", "as_json", "run_id", "on"})


def request(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """One round trip to groom's API: the queues live in the server's database and drain loop, not in this process."""
    from groom.cli import _serve_url

    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(  # noqa: S310 - local http url
        f"{_serve_url()}/api/{path}",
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


def refused(result: dict[str, Any], fallback: str) -> SystemExit:
    print(f"error: {result.get('error', fallback)}", file=sys.stderr)
    return SystemExit(1)


def _print_queues(result: dict[str, Any], as_json: bool = False) -> None:
    if result.get("config_error"):
        print(f"warning: config error: {result['config_error']}", file=sys.stderr)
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


def queues(as_json: bool = False) -> None:
    """List every available workflow, its concurrency, and how many items are running."""
    _, result = request("GET", "dispatch/queues")
    _print_queues(result, as_json=as_json)


def reload_queues(as_json: bool = False) -> None:
    """Refresh discovered and registered workflows and drain pending queues."""
    _, result = request("POST", "dispatch/reload")
    _print_queues(result, as_json=as_json)


def add(path: str, as_json: bool = False) -> None:
    """Register an external workflow executable by path."""
    _, result = request("POST", "dispatch/workflows", {"path": path})
    if not result.get("ok"):
        raise refused(result, f"could not add workflow: {path}")
    if as_json:
        print(json.dumps(result, indent=2))
        return
    print(f"added {result['workflow']} ({result['path']})")


def remove(workflow: str) -> None:
    """Unregister a manually added external workflow."""
    status, result = request("DELETE", f"dispatch/workflows/{workflow}")
    if status >= 400 or not result.get("ok"):
        raise refused(result, f"workflow is not manually registered: {workflow}")
    print(f"removed {workflow}")


def _catalog_params_for(workflow: str, machine: str) -> list[CatalogParam] | None:
    if machine:
        _, listed = request("GET", "machines")
        known = {row["name"]: row["workflows"] for row in listed["machines"]}
        if machine not in known:
            raise refused({}, f"no such machine: {machine}")
        rows, name_key = known[machine], "workflow"
    else:
        _, result = request("GET", "dispatch/queues")
        rows, name_key = result.get("queues", []), "name"
    for row in rows:
        if row.get(name_key) == workflow:
            return [CatalogParam.model_validate(item) for item in (row.get("params") or [])]
    return None


def enqueue(queue: str, extra: list[str] | None = None) -> None:
    """Enqueue one run of a workflow using one typed flag per declared parameter."""
    raw_args = list(extra or [])
    placing = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    placing.add_argument("--on", default="")
    machine = placing.parse_known_args(raw_args)[0].on
    params_schema = _catalog_params_for(queue, machine)
    if params_schema is None:
        if "-h" in raw_args or "--help" in raw_args:
            print(f"usage: groom dispatch enqueue {queue} [--on MACHINE] [--dir PATH] [--run-id ID] [--json] [<workflow flags>...]")
            raise SystemExit(0)
        place = f" on {machine}; after installing it there, run `groom dispatch reload`" if machine else ""
        raise refused({}, f"no such workflow: {queue}{place}")

    parser = argparse.ArgumentParser(
        prog=f"groom dispatch enqueue {queue}",
        description=f"Enqueue one run of the '{queue}' workflow.",
        allow_abbrev=False,
    )
    parser.add_argument("--on", default="", help="Registered machine to run on (default: this computer).")
    parser.add_argument(
        "--dir", default="", help="Directory the run starts in (default: the current one). With --on, an absolute path on that machine."
    )
    parser.add_argument(
        "--run-id",
        default="",
        help="Name the run, for example coder-<story-id>. Default: a generated id.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")
    add_param_arguments(parser, params_schema, skip=_RESERVED_ENQUEUE_DESTS)

    parsed = parser.parse_args(raw_args)
    param_values = extract_param_values(parsed, params_schema, skip=_RESERVED_ENQUEUE_DESTS)
    body: dict[str, Any] = {"params": param_values, "launch_dir": parsed.dir or ("" if machine else os.getcwd())}
    if machine:
        body["machine"] = machine
    if parsed.run_id:
        body["run_id"] = parsed.run_id
    _, result = request("POST", f"dispatch/{queue}/items", body)
    if not result.get("ok"):
        raise refused(result, "enqueue failed")
    if result["item"].get("error"):
        raise refused(result["item"], "the run could not start")
    item_id = result["item"]["item_id"]
    run_id = result.get("run_id") or item_id
    if parsed.as_json:
        print(json.dumps({"item_id": item_id, "run_id": run_id, "workflow": queue}, indent=2))
        return
    place = f" on {machine}" if machine else ""
    print(f"enqueued {item_id} onto {queue}{place}, run {run_id}")


def _format_items(rows: list[dict]) -> str:
    if not rows:
        return "no items on this workflow."
    header = f"{'item':<14}{'state':<16}{'pid':>8}{'exit':>6}  {'on':<14}params"
    lines = [header, "-" * len(header)]
    for row in rows:
        lines.append(
            f"{row['item_id']:<14}{row.get('state') or row['status']:<16}"
            f"{(row.get('pid') or '-'):>8}{(row.get('exit_code') if row.get('exit_code') is not None else '-'):>6}"
            f"  {row.get('machine') or 'here':<14}{row.get('params') or {}}"
            + (f"\n  error: {row['error']}" if row.get("error") else "")
        )
    return "\n".join(lines)


def items(queue: str, as_json: bool = False) -> None:
    """List a workflow's items, newest first, each with its run's state."""
    _, result = request("GET", f"dispatch/{queue}/items")
    rows = result.get("items", [])
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    print(_format_items(rows))


def cancel(queue: str, item: str) -> None:
    """Delete a still-pending item before it ever spawns."""
    status, result = request("DELETE", f"dispatch/{queue}/items/{item}")
    if status == 404:
        raise refused(result, f"no such item on {queue}: {item}")
    if result.get("ok"):
        print(f"cancelled {item}")
        return
    print(f"{item} was not pending (already running or already terminal)", file=sys.stderr)
    raise SystemExit(1)


def stop(queue: str, item: str) -> None:
    """Send a running item Ctrl-C; its run records the interruption."""
    status, result = request("POST", f"dispatch/{queue}/items/{item}/stop")
    if status in (404, 409):
        raise refused(result, f"no such item on {queue}: {item}")
    if result.get("ok"):
        print(f"stopped {item}")
        return
    print(f"{item} was not running", file=sys.stderr)
    raise SystemExit(1)


def register_subparser(subparsers: argparse._SubParsersAction[Any]) -> None:
    """Attach the `groom dispatch` subcommand tree to the root CLI parser."""
    dispatch_parser = subparsers.add_parser(
        "dispatch",
        help="One queue per discovered or registered workflow: enqueue with typed flags, watch, cancel, stop, or register external workflows. "
        "Asks the running `groom serve` over HTTP.",
    )
    dispatch_verbs = dispatch_parser.add_subparsers(dest="verb", required=True)

    dp_queues = dispatch_verbs.add_parser(
        "queues", help="List every available workflow, its concurrency, and occupancy."
    )
    dp_queues.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")

    dp_reload = dispatch_verbs.add_parser(
        "reload", help="Refresh workflow discovery and drain pending queues against current config."
    )
    dp_reload.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")

    dp_add = dispatch_verbs.add_parser("add", help="Register an external workflow executable by path.")
    dp_add.add_argument("path", help="Path to an executable workflow program (or program name on PATH).")
    dp_add.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")

    dp_remove = dispatch_verbs.add_parser("remove", help="Unregister a manually added external workflow.")
    dp_remove.add_argument("workflow", help="The registered workflow's name.")

    dp_enqueue = dispatch_verbs.add_parser(
        "enqueue",
        help="Enqueue one run of a workflow using one flag per declared parameter. Run `groom dispatch enqueue <workflow> --help` for its flags.",
        add_help=False,
    )
    dp_enqueue.add_argument("queue", help="The workflow's name.")
    dp_enqueue.add_argument("extra", nargs=argparse.REMAINDER)

    dp_items = dispatch_verbs.add_parser("items", help="List a workflow's items, newest first.")
    dp_items.add_argument("queue", help="The workflow's name.")
    dp_items.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")

    dp_cancel = dispatch_verbs.add_parser("cancel", help="Drop a still-pending item before it ever spawns.")
    dp_cancel.add_argument("queue", help="The workflow's name.")
    dp_cancel.add_argument("item", help="The item id, from `enqueue` or `items`.")

    dp_stop = dispatch_verbs.add_parser("stop", help="Send a running item Ctrl-C; its run records the interruption.")
    dp_stop.add_argument("queue", help="The workflow's name.")
    dp_stop.add_argument("item", help="The item id, from `enqueue` or `items`.")
