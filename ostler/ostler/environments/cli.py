"""The `ostler env` argument parser and its dispatch."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from ostler import stack as unified_stack
from ostler.environments import commands, process, spec
from ostler.environments.render import SHARED
from ostler.qa import addresses


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    env = sub.add_parser(
        "env", help="bring up a local copy of the stack the books' stack.yml files declare")
    ops = env.add_subparsers(dest="env_op", required=True)

    def copy_flag(parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--copy", default="", metavar="NAME",
            help=f"which copy: a run's own one, or `{SHARED}` "
                 f"(default: ${addresses.LEASE_ENV}, else `{SHARED}`)")

    up = ops.add_parser("up", help="bring the targets and everything they need up")
    up.add_argument("targets", nargs="*", metavar="TARGET",
                    help="a book, or one `book:service` (default: the book you stand in)")
    copy_flag(up)
    up.add_argument("--fixtures", default="", metavar="SET[,SET]",
                    help="the fixture sets to load (default: each book's default-fixtures)")
    up.add_argument("--fresh", action="store_true",
                    help="drop the copy's data first, so its fixtures load again")
    up.add_argument("--wait", type=int, default=commands.DEFAULT_WAIT_SECONDS, metavar="SECONDS",
                    help="how long to wait for every service to be ready")
    up.add_argument("--json", action="store_true")

    reset = ops.add_parser(
        "reset", help="bring a copy back up on its own targets and fixture sets with its data reloaded")
    copy_flag(reset)
    reset.add_argument("--wait", type=int, default=commands.DEFAULT_WAIT_SECONDS, metavar="SECONDS",
                       help="how long to wait for every service to be ready")

    down = ops.add_parser("down", help="stop a copy and delete its secrets, data and rendered files")
    down.add_argument("name", nargs="?", default="", metavar="NAME",
                      help="the copy to take down, a run's id (default: --copy, else the shared copy)")
    copy_flag(down)
    down.add_argument("--keep-data", action="store_true",
                      help="keep the copy's volumes and files, so a later `down` drops them")
    down.add_argument("--json", action="store_true")

    ls = ops.add_parser("ls", help="list this stack's services, what each is and the copies running it")
    ls.add_argument("--all", action="store_true",
                    help="list every copy on this machine, of any repo, marking the orphaned and idle ones")
    ls.add_argument("--json", action="store_true")

    prune = ops.add_parser(
        "prune", help="tear down the copies whose worktree is gone and stop the idle ones")
    prune.add_argument("--dry-run", action="store_true", help="say what would be done and do nothing")
    prune.add_argument("--json", action="store_true")

    render = ops.add_parser("render", help="write the copy's compose file without starting it")
    render.add_argument("targets", nargs="*", metavar="TARGET")
    copy_flag(render)
    render.add_argument("--fixtures", default="", metavar="SET[,SET]")
    render.add_argument("--json", action="store_true")

    address = ops.add_parser("address", help="print the URL a copy publishes a name at")
    address.add_argument("name", metavar="NAME")
    copy_flag(address)
    address.add_argument("--json", action="store_true")

    execute = ops.add_parser(
        "exec", help="run a command under the secrets the stack root's `secrets:` names")
    copy_flag(execute)
    execute.add_argument("argv", nargs=argparse.REMAINDER, metavar="-- COMMAND")

    ops.add_parser("schema", help="print the JSON Schema of a stack.yml")

    check = ops.add_parser("check", help="check that every book's stack/stack.yml fits together")
    check.add_argument("--json", action="store_true")

    compose = ops.add_parser(
        "compose", help="run docker compose against a copy: `ostler env compose -- logs`")
    copy_flag(compose)
    compose.add_argument("compose_args", nargs=argparse.REMAINDER, metavar="-- ARGS")


def _run_book(args: argparse.Namespace, copy_name: str) -> Path | None:
    """The address book the run that leased *copy_name* handed this command, unless `--copy` names another copy."""
    book = os.environ.get(addresses.BOOK_ENV, "")
    if not book or os.environ.get(addresses.LEASE_ENV, "") != copy_name:
        return None
    return Path(book)


def run(args: argparse.Namespace, root: Path, *, code: Path | None = None) -> int:
    here = code if code is not None else Path.cwd()
    named = args.name if args.env_op == "down" else ""
    copy_name = named or getattr(args, "copy", "") or os.environ.get(addresses.LEASE_ENV, "") or SHARED
    fixtures = [item for item in getattr(args, "fixtures", "").split(",") if item]
    op = args.env_op
    if op == "compose":
        rest = args.compose_args[1:] if args.compose_args[:1] == ["--"] else args.compose_args
        argv = unified_stack.compose_argv(root, rest, copy_name=copy_name, code=here)
        if isinstance(argv, commands.EnvOutcome):
            print(argv.message, file=sys.stderr)
            return 1
        return subprocess.run(argv, check=False, env=process.docker_env()).returncode
    if op == "exec":
        rest = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if not rest:
            print("usage: ostler env exec [--copy NAME] [--] COMMAND...", file=sys.stderr)
            return 2
        outcome = commands.cmd_exec(root, rest, copy_name=copy_name, code=here)
        print(outcome.message, file=sys.stderr)
        return 1
    if op == "schema":
        print(json.dumps(spec.schema(), indent=2))
        return 0
    if op == "reset":
        return unified_stack.reset(root, copy_name, args.wait, code=here)
    if op == "up":
        outcome = unified_stack.up(root, args.targets, copy_name=copy_name, fixtures=fixtures,
                                   fresh=args.fresh, wait_seconds=args.wait, code=here, cwd=here)
    elif op == "down":
        outcome = unified_stack.down(root, copy_name=copy_name, keep_data=args.keep_data,
                                     code=here)
    elif op == "ls":
        outcome = unified_stack.ls(root, all_copies=args.all, code=here)
    elif op == "prune":
        outcome = unified_stack.prune(dry_run=args.dry_run)
    elif op == "render":
        outcome = unified_stack.render(root, args.targets, copy_name=copy_name, fixtures=fixtures,
                                       code=here, cwd=here)
    elif op == "address":
        outcome = unified_stack.address(root, args.name, copy_name=copy_name, code=here,
                                        book_file=_run_book(args, copy_name))
    else:
        outcome = unified_stack.check(root, code=here)
    if args.json:
        print(json.dumps(outcome.data, indent=2))
    else:
        print(outcome.message, file=sys.stdout if outcome.ok else sys.stderr)
    return 0 if outcome.ok else 1
