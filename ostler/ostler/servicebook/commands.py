"""The commands of a book in the new form, run in place of the old ones when the named book is in it."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books
from ostler.environments import runtime
from ostler.servicebook import words
from ostler.servicebook.cases import Key, Reader, listing
from ostler.servicebook.checking import check, explain, search
from ostler.servicebook.loading import Book, BookError, Library, book_folder, is_new_form
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.pages import Pages
from ostler.servicebook.platform import Resources, state_names, things_of
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.report import Report
from ostler.servicebook.routes import Routes
from ostler.servicebook.scope import affected, reach
from ostler.servicebook.stack import Stack, StackError, read_stack
from ostler.servicebook.stamping import missing, stale, stamp, verified


def add_parsers(sub: Any) -> None:
    up = sub.add_parser("up", help="start the stack of a repository's books, and print where each part answers")
    up.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")
    up.add_argument("--fresh", action="store_true", help="take the running copy down first, with its data")
    down = sub.add_parser("down", help="take that stack down, with its data and its secrets")
    down.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")
    listed = sub.add_parser("cases", help="list every case the books declare, with no stack: what varies, and what comes out")
    listed.add_argument("target", nargs="?", help="one book; omitted, every book of the repository you are in")
    listed.add_argument("--changed", action="append", default=[], metavar="NAME",
                        help="only the cases a change touches: `path::symbol` of the code, or an element or a flag of a book; repeatable")
    listed.add_argument("--since", metavar="COMMIT", help="only the cases the code changed since this commit touches; needs --app")
    listed.add_argument("--app", help="the app's root, to find the declaration nearest to a changed symbol")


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
        things = things_of(stack)
        if things is None:
            report.notes.append("resources not compared: ostler reads only an AWS stand-in, named by a queue of stack.yml")
        else:
            Resources(book, report, library.find, things=things, names=state_names(stack.copy)).play()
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
        if not only:
            report.notes += covered(player.judge.outcomes, library, book)
    finally:
        pages.close()
    return report


def covered(outcomes: Outcomes, library: Library, book: Book) -> Iterator[str]:
    """For each surface, what of its outcomes the play showed."""
    routes = Routes(outcomes.reader, library.siblings(book.repository))
    for each in outcomes.reader.interfaces(book):
        total, left = outcomes.unseen(each, routes.untested(each))
        yield f"{each.__name__}: {total - len(left)} of {total} outcomes to test came out"
        yield from (f"  not seen: {one}" for one in left)


def cases(library: Library, modules: list[str], changed: list[str], *, since: str | None, app: str | None) -> int:
    """Print the cases of some books: all of them, or the ones a change touches."""
    reader = Reader(library)
    opened = [library.book(each) for each in modules]
    found = reach(reader, opened, changed, since=since, app=app)
    routes = Routes(reader, sorted({module for book in opened for module in library.siblings(book.repository)}))
    for each, shown in found.surfaces:
        print(listing(reader.cases(each, shown), routes.untested(each)), end="\n\n")
    print_routes(routes, found.surfaces)
    if found.same:
        print(f"reached, and the same whatever the change: {', '.join(found.same)}")
    for one in found.lost:
        print(f"no declaration names {one.removesuffix('::')}: the books do not say what it changes")
    return 1 if found.lost else 0


def print_routes(routes: Routes, surfaces: list[tuple[Any, Iterable[Key]]]) -> None:
    """Print what brings each state of the cases above to each of its values."""
    if states := routes.states(surfaces):
        print("how each state gets there", *routes.listing(states), sep="\n", end="\n\n")
    if ids := list(routes.ids(surface for surface, _ in surfaces)):
        print("where each id comes from", *ids, sep="\n", end="\n\n")


UNREAD = {
    "run": ("env",), "check": ("env",), "explain": ("env",), "stale": ("since", "story"),
    "verified": ("story",), "affected": ("story",), "missing": ("files",),
}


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
    if args.command == "cases":
        modules = [args.target] if args.target else library.siblings(here)
        if not modules:
            raise BookError(f"no book of {here} is in the new form")
        return cases(library, modules, args.changed, since=args.since, app=args.app)
    module = getattr(args, "service", None)
    if not module or not is_new_form(book_folder(library.root, module) / "service.py"):
        return None
    if unread := [f"--{flag}" for flag in UNREAD.get(args.command, ()) if getattr(args, flag, None)]:
        raise BookError(f"{module} is in the new form, whose `{args.command}` takes no {', '.join(unread)}")
    book = library.book(module)
    verbs: dict[str, Callable[[], int]] = {
        "run": lambda: play(library, book, only=_named(book, [*args.only, *(args.journey or ())]), fresh=args.fresh_data),
        "check": lambda: check(library, book, stack_of, args.app),
        "explain": lambda: explain(library, book, args.name),
        "stale": lambda: stale(book, args.app),
        "stamp": lambda: stamp(book, args.app, args.elements, audited=args.audited),
        "verified": lambda: verified(book, args.app),
        "missing": lambda: missing(book, args.app, args.under),
        "affected": lambda: affected(library, book, app=args.app, since=args.since, out=args.out),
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
