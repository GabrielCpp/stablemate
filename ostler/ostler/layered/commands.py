"""The commands of `ostler book` on a book whose service imports `ostler.words`."""

import argparse
import sys
from collections.abc import Callable, Iterable
from contextlib import nullcontext
from pathlib import Path

from ostler import words
from ostler.layered import checking, wiring
from ostler.layered.play import report
from ostler.layered.play.browser import Browser
from ostler.layered.play.placed import Placed
from ostler.layered.play.session import Session
from ostler.servicebook.stack import StackError
from ostler.stack import open_v1_stack

FORM = "from ostler.words import"
NOT_JUDGED = 3


def is_layered(folder: Path) -> bool:
    front = folder / "service.py"
    return front.is_file() and FORM in front.read_text(encoding="utf-8")


def folder_of(root: Path, module: str) -> Path:
    return root.joinpath(*module.split("."))


def listed(module: str, found: Iterable[str]) -> int:
    found = list(found)
    for each in found:
        print(f"{module}: {each}")
    print(f"{module}: {len(found)} to fix" if found else f"{module}: clean")
    return 1 if found else 0


def check(root: Path, args: argparse.Namespace) -> int:
    folder = folder_of(root, args.service)
    return listed(args.service, [*checking.findings(folder), *checking.absent_files(folder)])


def run(root: Path, args: argparse.Namespace) -> int:
    """Plays the book on a copy of the stack that starts empty and is taken down after."""
    folder = folder_of(root, args.service)
    if check(root, args):
        return 1
    ns = checking.opened(folder)
    only = {name.strip() for each in args.only for name in each.split(",")}
    if lost := sorted(only - {name for name, value in ns.items() if isinstance(value, type) and issubclass(value, words.Entry)}):
        print(f"error: {args.service} has no entry {', '.join(lost)}", file=sys.stderr)
        return 2
    stack = None
    try:
        stack = open_v1_stack(root, args.service.split(".")[1], copy_name=args.copy or f"play-{folder.name}", code=Path.cwd())
        app = Placed(stack, args.service)
        stack.down()
        stack.up()
        with Browser(app.page()) if wiring.sub_of(ns, words.Screen) else nullcontext() as window:
            played = Session(ns, folder, app, app.settings(ns), app.outside(), window).play(only)
    except StackError as gone:
        print(f"could not judge: {gone}", file=sys.stderr)
        return NOT_JUDGED
    finally:
        if stack is not None:
            stack.down()
    said = report.text(args.service, "local", played)
    if args.out:
        Path(args.out).write_text(said + "\n", encoding="utf-8")
    print(said)
    return 0 if played.green else 1


VERBS: dict[str, Callable[[Path, argparse.Namespace], int]] = {"check": check, "run": run}


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a layered book, or None when the older forms answer."""
    module = getattr(args, "service", None)
    if not module or not is_layered(folder_of(Path(root), module)):
        return None
    if args.command not in VERBS:
        print(f"error: {module} has no `{args.command}`. It has {', '.join(VERBS)}", file=sys.stderr)
        return 2
    return VERBS[args.command](Path(root), args)
