"""The commands of a book in the new form, run in place of the old ones when the named book is in it."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books
from ostler.environments import runtime
from ostler.servicebook import words
from ostler.servicebook.checking import check, explain, search
from ostler.servicebook.loading import Book, BookError, Library, book_folder, is_new_form
from ostler.servicebook.pages import Pages
from ostler.servicebook.platform import Resources, state_names, things_of
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Stack, StackError, read_stack
from ostler.servicebook.stamping import stale, stamp, verified


def add_parsers(sub: Any) -> None:
    up = sub.add_parser("up", help="start the stack of a repository's books, and print where each part answers")
    up.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")
    up.add_argument("--fresh", action="store_true", help="take the running copy down first, with its data")
    down = sub.add_parser("down", help="take that stack down, with its data and its secrets")
    down.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")


def stack_of(library: Library, repository: str) -> Stack:
    file = library.root / "services" / repository / "stack" / "stack.yml"
    if not file.is_file():
        raise StackError(f"the books of {repository} have no stack: {file} does not exist")
    return read_stack(file, books.book_checkouts(Path.cwd()), runtime.home().parent / "stacks")


def up(library: Library, repository: str, *, fresh: bool) -> int:
    stack = stack_of(library, repository)
    if fresh:
        stack.down()
    stack.up()
    for name, address in sorted(stack.addresses().items()):
        print(f"{name:<14} {address}")
    return 0


def play(library: Library, book: Book, *, only: tuple[str, ...], fresh: bool) -> int:
    if book.vendor:
        raise BookError(f"{book.module} is a vendor's book: it is played through the books that call it")
    stack = stack_of(library, book.repository)
    stack.up()
    kept = not stack.ours
    if fresh and kept:
        stack.down()
        stack.up()
    try:
        report = play_on(stack, library, book, only)
    finally:
        if not kept:
            stack.down()
    print(report.text())
    return 1 if report.findings else 0


def play_on(stack: Stack, library: Library, book: Book, only: tuple[str, ...]) -> Report:
    report = Report(book.module, "local", print, unseen=len(book.unseen))
    if book.of(words.Resource) and not only:
        Resources(book, report, library.find, things=things_of(stack), names=state_names(stack.copy)).play()
    if not book.service.entries:
        return report
    player = Player(library, stack, report)
    player.pages = pages = Pages(player)
    try:
        for kind, of in (("journeys", words.Journey), ("promises", words.Promise)):
            for each in book.of(of):
                if not only or each.__name__ in only:
                    player.journey(each, kind)
        Probes(player, pages, book, only=only).play()
    finally:
        pages.close()
    return report


def _named(book: Book, given: list[str]) -> tuple[str, ...]:
    only = tuple(name.strip() for item in given for name in item.split(",") if name.strip())
    for name in only:
        if name not in book.elements:
            raise BookError(f"{book.module} has no element named {name}")
    return only


def _read(args: argparse.Namespace, root: Path) -> int | None:
    here = books.config.repository_name(Path.cwd())
    library = Library(root)
    if args.command in ("up", "down"):
        repository = args.target or here
        if args.command == "up":
            return up(library, repository, fresh=args.fresh)
        stack_of(library, repository).down()
        return 0
    if args.command == "search":
        modules = [args.service] if args.service else library.siblings(here)
        known = [each for each in modules if is_new_form(book_folder(library.root, each) / "service.py")]
        return search(library, known, args.term, args.kind) if known else None
    module = getattr(args, "service", None)
    if not module or not is_new_form(book_folder(library.root, module) / "service.py"):
        return None
    book = library.book(module)
    verbs: dict[str, Callable[[], int]] = {
        "run": lambda: play(library, book, only=_named(book, [*args.only, *(args.journey or ())]), fresh=args.fresh_data),
        "check": lambda: check(library, book, stack_of, args.app),
        "explain": lambda: explain(library, book, args.name),
        "stale": lambda: stale(book, args.app),
        "stamp": lambda: stamp(book, args.app, args.elements, audited=args.audited),
        "verified": lambda: verified(book, args.app),
    }
    if args.command not in verbs:
        raise BookError(f"{module} is in the new form, which has no `{args.command}` yet. It has {', '.join(verbs)}, up, down")
    return verbs[args.command]()


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a book in the new form, or None when the old commands answer."""
    sys.dont_write_bytecode = True
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    try:
        return _read(args, Path(root))
    except (BookError, StackError) as refused:
        print(f"error: {refused}", file=sys.stderr)
        return 2
