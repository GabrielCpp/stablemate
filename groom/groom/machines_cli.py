"""The `groom machines` and `groom worker` verbs."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
from typing import Any

from groom.dispatch_cli import refused, request

DEFAULT_LINK = "ws://127.0.0.1:8788"

CONTROL_ACTIONS = (
    "status",
    "questions",
    "answer",
    "stop",
    "reload",
    "switch-cli",
    "switch-profile",
)


def add(name: str) -> None:
    """Register a machine and print its token alone, so it can be piped into a file."""
    _, result = request("POST", "machines", {"name": name})
    if not result.get("ok"):
        raise refused(result, f"could not add machine: {name}")
    print(result["token"])


def show(as_json: bool = False) -> None:
    """List the registered machines, whether each is connected and what it can run."""
    _, result = request("GET", "machines")
    rows = result.get("machines", [])
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("no machines registered.")
        return
    for row in rows:
        workflows = ", ".join(entry["workflow"] for entry in row["workflows"]) or "no workflows"
        print(f"{row['name']:<24}{_presence(row):<28}{workflows}")


def _presence(row: dict[str, Any]) -> str:
    if row["connected"]:
        return "connected"
    if row["last_seen"] is None:
        return "never connected"
    return "last seen " + time.strftime("%Y-%m-%d %H:%M", time.localtime(row["last_seen"]))


def remove(name: str) -> None:
    """Forget a machine: its token opens nothing, and its live items fail."""
    _, result = request("DELETE", f"machines/{name}")
    if not result.get("ok"):
        raise refused(result, f"no such machine: {name}")
    print(f"removed {name}")


def _parse_control_params(specs: list[str]) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for spec in specs:
        key, sep, raw_value = spec.partition("=")
        if not sep or not key.strip():
            raise refused({}, f"--param wants NAME=VALUE, got {spec!r}")
        try:
            value: Any = json.loads(raw_value)
        except ValueError:
            value = raw_value
        parsed[key.strip()] = value
    return parsed


def _build_control_request(
    action: str,
    *,
    target: str | None = None,
    params: list[str] | None = None,
    at_boundary: bool = False,
    core: bool = False,
    gate: str = "",
    text: str | None = None,
) -> dict[str, Any]:
    param_specs = list(params or [])
    if action in ("switch-cli", "switch-profile"):
        if not target:
            raise refused({}, f"{action} requires a target name")
    elif target:
        raise refused({}, f"{action} takes no target name (got {target!r})")
    if param_specs and action != "reload":
        raise refused({}, f"{action} takes no --param")
    if (at_boundary or core) and action not in ("reload", "switch-cli"):
        raise refused({}, f"{action} takes no --at-boundary or --core")
    if (gate or text is not None) and action != "answer":
        raise refused({}, f"{action} takes no --gate or --text")

    if action == "switch-cli":
        return {"action": "reload", "core": True, "at_boundary": at_boundary, "cli": target or ""}
    if action == "switch-profile":
        return {"action": "switch-profile", "profile": target or ""}
    if action == "reload":
        payload: dict[str, Any] = {"action": "reload", "core": core, "at_boundary": at_boundary}
        if param_specs:
            payload["params"] = _parse_control_params(param_specs)
        return payload
    if action == "answer":
        if text is None:
            if sys.stdin.isatty():
                raise refused({}, "answer needs --text TXT or stdin")
            text = sys.stdin.read()
        return {"action": "answer", "path": gate, "body": text}
    return {"action": action}


def _print_control_reply(action: str, machine: str, run_id: str, reply: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(reply, indent=2))
        if reply.get("ok") is False:
            raise SystemExit(1)
        return
    if reply.get("ok") is False:
        raise refused(reply, f"{action} rejected by {run_id} on {machine}")
    if action == "status":
        if not reply:
            print(f"{run_id} on {machine}: no status reply")
            return
        for key in sorted(reply):
            print(f"{key}: {reply[key]}")
        return
    if action == "questions":
        entries = [q for q in (reply.get("questions") or []) if isinstance(q, dict)]
        if not entries:
            print(f"{run_id} on {machine} is not blocked on an operator gate")
            return
        for entry in entries:
            print(f"gate: {entry.get('path', '')} ({entry.get('kind', '')})")
            question = str(entry.get("question", "")).strip()
            if question:
                print(question)
        return
    if action == "answer":
        path = reply.get("path", "")
        print(f"answered {path}" if path else f"answered {run_id} on {machine}")
        return
    print(f"{action} sent to {run_id} on {machine}: {json.dumps(reply)}")


def control(
    machine: str,
    run_id: str,
    action: str,
    *,
    target: str | None = None,
    params: list[str] | None = None,
    at_boundary: bool = False,
    core: bool = False,
    gate: str = "",
    text: str | None = None,
    as_json: bool = False,
) -> None:
    """Send one control request to a run hosted on ``machine``."""
    payload = _build_control_request(
        action,
        target=target,
        params=params,
        at_boundary=at_boundary,
        core=core,
        gate=gate,
        text=text,
    )
    encoded = urllib.parse.quote(machine, safe="")
    status, result = request("POST", f"machines/{encoded}/control", {"run_id": run_id, "request": payload})
    if status >= 400 or not result.get("ok"):
        raise refused(result, f"control failed on {machine} for {run_id}")
    reply = result.get("reply")
    _print_control_reply(action, machine, run_id, reply if isinstance(reply, dict) else {}, as_json=as_json)


def register_subparser(subparsers: argparse._SubParsersAction[Any]) -> None:
    """Attach `groom machines` and `groom worker` to the root CLI parser."""
    machines_parser = subparsers.add_parser("machines", help="The other computers groom may send runs to.")
    verbs = machines_parser.add_subparsers(dest="verb", required=True)
    adding = verbs.add_parser("add", help="Register a machine and print the token its worker needs, once.")
    adding.add_argument("name", help="A name for the machine, used with `groom dispatch enqueue --on`.")
    listing = verbs.add_parser("list", help="Each machine, whether it is connected, and its workflows.")
    listing.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")
    removing = verbs.add_parser("remove", help="Forget a machine and fail the items it still had.")
    removing.add_argument("name", help="The machine's name.")

    controlling = verbs.add_parser("control", help="Send a workhorse control request to a run on a remote machine.")
    controlling.add_argument("machine", help="The registered machine's name.")
    controlling.add_argument("run_id", help="The run id on that machine.")
    controlling.add_argument("action", choices=CONTROL_ACTIONS, help="Control action to send.")
    controlling.add_argument("target", nargs="?", default=None, metavar="NAME", help="Target for switch-cli or switch-profile.")
    controlling.add_argument("--param", action="append", default=[], metavar="NAME=VALUE", help="Override workflow param on reload.")
    controlling.add_argument("--at-boundary", action="store_true", help="Apply reload or switch-cli at the next state boundary.")
    controlling.add_argument("--core", action="store_true", help="Also reload workhorse itself on reload.")
    controlling.add_argument("--gate", default="", metavar="PATH", help="Gate file path for answer.")
    controlling.add_argument("--text", default=None, metavar="TXT", help="Answer text (or pipe on stdin).")
    controlling.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")

    worker = subparsers.add_parser(
        "worker", help="Run on another computer: take runs from groom and send back everything they write."
    )
    worker.add_argument("--name", required=True, help="The name given to `groom machines add`.")
    worker.add_argument("--token-file", required=True, help="File holding the token that command printed.")
    worker.add_argument(
        "--url", default=DEFAULT_LINK, help="Where groom's machine link is reached from here (default: %(default)s)."
    )


def run(args: argparse.Namespace) -> None:
    """Run the parsed `machines` or `worker` command."""
    if args.command == "worker":
        from groom import machine_worker

        machine_worker.run(args.name, args.url, args.token_file)
    elif args.verb == "add":
        add(args.name)
    elif args.verb == "remove":
        remove(args.name)
    elif args.verb == "control":
        control(
            args.machine,
            args.run_id,
            args.action,
            target=args.target,
            params=args.param,
            at_boundary=args.at_boundary,
            core=args.core,
            gate=args.gate,
            text=args.text,
            as_json=args.as_json,
        )
    else:
        show(as_json=args.as_json)
