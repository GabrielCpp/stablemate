"""The `groom machines` and `groom worker` verbs."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from groom.dispatch_cli import refused, request

DEFAULT_LINK = "ws://127.0.0.1:8788"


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
    else:
        show(as_json=args.as_json)
