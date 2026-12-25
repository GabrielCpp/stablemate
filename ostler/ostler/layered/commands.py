"""The commands of `ostler book` on a book whose service imports `ostler.words`."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

from ostler import words
from ostler._vendor.stablemate_core import books
from ostler.book.index import services_of
from ostler.layered import changes, checking, sources, telling, wiring
from ostler.layered.play import report
from ostler.layered.play.browser import Browser
from ostler.layered.play.placed import Placed
from ostler.layered.play.session import Session
from ostler.layered.shelf import folder_of, is_layered, listed, refused
from ostler.servicebook.stack import StackError
from ostler.stack import open_v1_stack

NOT_JUDGED = 3
ELSEWHERE = ("search", "files", "pages")


def check(root: Path, args: argparse.Namespace) -> int:
    folder = folder_of(root, args.service)
    found = [*checking.findings(folder), *checking.absent_files(folder)]
    if sources.is_kept(folder):
        found += sources.unsaid(folder, sources.read(folder))
        if getattr(args, "app", None):
            found += changes.behind(changes.opened(root, args))
    return listed(args.service, found)


def run(root: Path, args: argparse.Namespace) -> int:
    """Plays the book on a copy of the stack that starts empty and is taken down after."""
    if any(getattr(args, flag, None) for flag in ("journey", "cells", "parity")):
        return refused(f"{args.service} holds no journeys and no cells. Name its entries with --only")
    folder = folder_of(root, args.service)
    if check(root, args):
        return 1
    ns = checking.opened(folder)
    only = {name.strip() for each in args.only for name in each.split(",")}
    if lost := sorted(only - {name for name, value in ns.items() if isinstance(value, type) and issubclass(value, words.Entry)}):
        return refused(f"{args.service} has no entry {', '.join(lost)}")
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
    if args.out:
        report.write(args.service, played, Path(args.out))
    print(report.text(args.service, "local", played))
    return 0 if played.green else 1


VERBS: dict[str, Callable[[Path, argparse.Namespace], int]] = {
    "affected": changes.affected,
    "cells": changes.cells,
    "check": check,
    "decisions": telling.decided,
    "explain": telling.explain,
    "index": telling.indexed,
    "missing": changes.missing,
    "run": run,
    "stale": changes.stale,
    "stamp": changes.stamp,
    "verified": changes.stale,
}


def every(args: argparse.Namespace, root: Path) -> int | None:
    """A command on each layered book of the repository. None sends the books of the older forms, where some stand beside, to their own command."""
    found = [module for module in services_of(str(root), books.service_package(Path.cwd())) if is_layered(folder_of(root, module))]
    if not found or args.command not in ("check", "affected"):
        return None
    codes = [VERBS[args.command](root, argparse.Namespace(**{**vars(args), "service": module})) for module in found]
    older = any((folder / "service.py").is_file() and not is_layered(folder) for folder in (folder_of(root, each) for each in services_of(str(root))))
    return None if older and not any(codes) else max(codes)


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a layered book, or None when the older forms answer."""
    module = getattr(args, "service", None)
    if not module:
        return every(args, Path(root))
    if args.command in ELSEWHERE or not is_layered(folder_of(Path(root), module)):
        return None
    if args.command not in VERBS:
        return refused(f"{module} has no `{args.command}`. It has {', '.join(VERBS)}")
    try:
        return VERBS[args.command](Path(root), args)
    except words.Refused as gone:
        return refused(str(gone))
