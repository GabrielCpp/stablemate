"""The commands of `ostler book` on a book whose service imports `ostler.words`."""

import argparse
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

from ostler.layered import checking

FORM = "from ostler.words import"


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


VERBS: dict[str, Callable[[Path, argparse.Namespace], int]] = {"check": check}


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a layered book, or None when the older forms answer."""
    module = getattr(args, "service", None)
    if not module or not is_layered(folder_of(Path(root), module)):
        return None
    if args.command not in VERBS:
        print(f"error: {module} has no `{args.command}`. It has {', '.join(VERBS)}", file=sys.stderr)
        return 2
    return VERBS[args.command](Path(root), args)
