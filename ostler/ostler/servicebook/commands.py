"""The commands of a book in the new form, run in place of the old ones when the named book is in it."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

from ostler import stack as unified_stack
from ostler._vendor.stablemate_core import books
from ostler.environments.render import SHARED
from ostler.qa import addresses
from ostler.servicebook import migration, words
from ostler.servicebook.cases import Key, Reader, listing
from ostler.servicebook.checking import check, explain, search
from ostler.servicebook.followers import plays_named
from ostler.servicebook.journeying import journey
from ostler.servicebook.loading import Book, BookError, Library, book_folder, is_new_form, open_library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.qa_record import ServiceBookQaRecorder
from ostler.servicebook.report import Report
from ostler.servicebook.routes import Routes
from ostler.servicebook.scenarios import scenarios, unplayed
from ostler.servicebook.scope import affected, reach
from ostler.servicebook.stack import Stack, StackError
from ostler.servicebook.stamping import STAMPS, missing, parse_apps, stale, stamp, unread, verified
from ostler.servicebook.trust import (
    TrustCounts, collapse_notes, collapse_value_buckets, format_trust_summary, row_bucket,
)
from ostler.servicebook.verbs import (
    cells_command,
    cells_from_file,
    decisions_command,
    index_command,
    write_play_report,
)
from ostler.servicebook.surfacing import surfaces
from ostler.servicebook.untaken import untaken
from ostler.stack_v1 import renew


def add_parsers(sub: Any) -> None:
    up = sub.add_parser("up", help="start the stack of a repository's books, and print where each part answers")
    up.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")
    up.add_argument("--copy", default="", metavar="NAME", help="which copy: a run's own one, or `shared`")
    up.add_argument("--fresh", action="store_true", help="take the running copy down first, with its data")
    down = sub.add_parser("down", help="take that stack down, with its data and its secrets")
    down.add_argument("target", nargs="?", help="the repository; omitted, the one you are in")
    down.add_argument("--copy", default="", metavar="NAME", help="which copy to take down")
    listed = sub.add_parser("cases", help="list every case the books declare, with no stack: what varies, and what comes out")
    listed.add_argument("target", nargs="?", help="one book; omitted, every book of the repository you are in")
    listed.add_argument("--changed", action="append", default=[], metavar="NAME",
                        help="only the cases a change touches: `path::symbol` of the code, or an element or a flag of a book; repeatable")
    listed.add_argument("--since", metavar="COMMIT", help="only the cases the code changed since this commit touches; needs --app")
    listed.add_argument("--app", action="append", default=[], help="the app's root (or repo=path); repeatable")
    listed.add_argument("--summary", action="store_true", help="print only the per-service trust summary")
    acted = sub.add_parser("scenarios", help="list each use case of the repository's manuals with the scenario that plays it, and fail on one with none")
    acted.add_argument("service")
    acted.add_argument("--write", action="store_true", help="write a scenario for each use case that has none, with its steps quoted and nothing shown yet")


def _copy_name(given: str = "") -> str:
    return given or os.environ.get(addresses.LEASE_ENV, "") or SHARED


def stack_of(library: Library, repository: str, *, copy_name: str = "", code: Path | None = None) -> Stack:
    return unified_stack.open_v1_stack(library.root, repository, copy_name=_copy_name(copy_name), code=code)


def up(library: Library, repository: str, *, fresh: bool, copy_name: str = "") -> int:
    outcome = unified_stack.up(
        library.root,
        [repository] if repository else (),
        copy_name=_copy_name(copy_name),
        fresh=fresh,
        code=Path.cwd(),
    )
    if not outcome.ok:
        raise StackError(outcome.message)
    addrs = outcome.data.get("addresses") or {}
    if addrs:
        for name, address in sorted(addrs.items()):
            print(f"{name:<14} {address}")
    else:
        print(outcome.message)
    return 0


def play(
    library: Library, book: Book, *, only: tuple[str, ...] = (), skip: tuple[str, ...] = (),
    fresh: bool = False, copy_name: str = "", out: str | None = None, cells_file: str | None = None,
    append_qa: bool = False,
) -> int:
    if book.vendor:
        raise BookError(f"{book.module} is a vendor's book: it is played through the books that call it")
    selected = only
    if cells_file:
        selected = cells_from_file(cells_file)
        if not selected:
            report = Report(book.module, "local", print, unseen=len(book.unseen))
            if out:
                write_play_report(report, book, out)
            print(report.text())
            return 0
    recorder: ServiceBookQaRecorder | None = None
    if out and not cells_file:
        out_path = Path(out)
        spec_dir = out_path.parent if out_path.name == "qa" else out_path
        recorder = ServiceBookQaRecorder(spec_dir, book.module, append=append_qa)
    stack = None
    try:
        stack = stack_of(library, book.repository, copy_name=copy_name, code=Path.cwd())
        stack.up()
        kept = not stack.ours
        if fresh and kept:
            renew(library.root, stack)
    except StackError as exc:
        print(f"could not judge: {exc}", file=sys.stderr)
        if stack is not None and stack.ours:
            stack.down()
        if recorder is not None:
            recorder.close(ok=False, invalid=True)
        return 3
    try:
        report = play_on(stack, library, book, selected, skip=skip, recorder=recorder)
    except Exception:
        if recorder is not None:
            recorder.close(ok=False, invalid=True)
        raise
    finally:
        if not kept:
            stack.down()
    if recorder is not None:
        recorder.close(ok=not report.findings)
    if out:
        write_play_report(report, book, out)
    print(report.text())
    return 1 if report.findings else 0


def play_on(
    stack: Stack,
    library: Library,
    book: Book,
    only: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    recorder: ServiceBookQaRecorder | None = None,
) -> Report:
    report = Report(book.module, "local", print, unseen=len(book.unseen))
    if not book.service.entries:
        return report
    player = Player(library, stack, report)
    player.recorder = recorder
    player.pages = pages = surfaces(player, book)
    if recorder is not None:
        recorder.prepare_pages(pages)
    named, untaken = plays_named(book, only)
    report.notes += [f"not played: no journey goes through {name}" for name in untaken]
    try:
        for kind, of in (("journeys", words.Journey), ("promises", words.Promise)):
            for each in book.of(of):
                if each.__name__ not in skip and (not only or each.__name__ in named):
                    journey(player, each, kind)
        Probes(player, pages, book, only=only).play()
        if not only:
            report.notes += covered(player.judge.outcomes, library, book)
            report.notes += unplayed(library, book)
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


def _stamps_status(book: Book, library: Library, apps: Mapping[str, str]) -> str:
    if book.vendor:
        return "vendor"
    if not (book.folder / STAMPS).is_file():
        return "missing"
    app = apps.get(book.repository)
    if not app:
        return f"unchecked (repo {book.repository} not provided)"
    told = unread(book, app, library=library, apps=apps)
    if told.unchecked:
        return f"unchecked ({', '.join(told.unchecked)})"
    return "stale" if (told.elements or told.files) else "current"


def _trust_counts(reader: Reader, routes: Routes, book: Book, apps: Mapping[str, str]) -> TrustCounts:
    playable = unseen_p = unseen_u = outage = 0
    collapsed: list[str] = []
    for surface in reader.interfaces(book):
        found = reader.cases(surface)
        untested = routes.untested(surface)
        vbuckets = collapse_value_buckets(reader, surface, routes)
        collapsed.extend(collapse_notes(reader, surface))
        for row in found.rows:
            kind, _ = row_bucket(surface, found.varied, row.values, untested, book.unseen, vbuckets)
            if kind == "playable":
                playable += 1
            elif kind == "unseen_proven":
                unseen_p += 1
            elif kind == "unseen_unproven":
                unseen_u += 1
            else:
                outage += 1
    return TrustCounts(
        book.service.name, book.module, _stamps_status(book, reader.library, apps),
        playable, unseen_p, unseen_u, outage, collapsed, book.service.format,
    )


def cases(
    library: Library,
    modules: list[str],
    changed: list[str],
    *,
    since: str | None,
    app: str | None,
    summary_only: bool = False,
    show_summary: bool = False,
    apps: Mapping[str, str] | None = None,
) -> int:
    """Print the cases of some books, with a per-service trust summary on repo-wide or --summary runs."""
    reader = Reader(library)
    opened = [library.book(each) for each in modules]
    all_mods = sorted({module for book in opened for module in library.siblings(book.repository)})
    routes = Routes(reader, all_mods)
    app_map = dict(apps or {})
    if app and opened:
        app_map.setdefault(opened[0].repository, app)
    if summary_only or show_summary:
        counts = [_trust_counts(reader, routes, book, app_map) for book in opened]
        print(format_trust_summary(counts))
        if summary_only:
            return 0
        print()
    found = reach(reader, opened, changed, since=since, app=app)
    for each, shown in found.surfaces:
        home = library.home(each)
        vbuckets = collapse_value_buckets(reader, each, routes)
        notes = collapse_notes(reader, each)
        print(listing(reader.cases(each, shown), routes.untested(each), unseen_entries=home.unseen, value_buckets=vbuckets, notes=notes), end="\n\n")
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


def check_project(library: Library, apps: Mapping[str, str], *, strict: bool, repository: str | None, before_build: bool = False) -> int:
    """Check every new-form book of one repository (or every repository under services/), reporting unchecked repos."""
    repos = [repository] if repository else sorted(
        p.name for p in (library.root / "services").iterdir() if p.is_dir() and not p.name.startswith("__")
    ) if (library.root / "services").is_dir() else []
    failed = 0
    unchecked: list[str] = []
    checked = 0
    for repo in repos:
        mods = library.siblings(repo)
        if not mods:
            continue
        for mod in mods:
            book = library.book(mod)
            app = apps.get(repo) if not book.vendor else None
            if not book.vendor and app is None and repo not in unchecked:
                unchecked.append(repo)
            checked += 1
            if check(library, book, stack_of, app, before_build=before_build) != 0:
                failed += 1
    if checked == 0:
        return 1
    verdict = f"project check: {checked} books, {failed} broken"
    if unchecked:
        verdict += f", {len(unchecked)} unchecked ({', '.join(unchecked)})"
    print(verdict)
    if failed or (strict and unchecked):
        return 1
    return 0


UNREAD = {
    "run": ("env",), "check": ("env",), "explain": ("env",), "missing": ("files",),
}


def _named(book: Book, given: list[str]) -> tuple[str, ...]:
    only = tuple(name.strip() for item in given for name in item.split(",") if name.strip())
    for name in only:
        if name not in book.elements:
            raise BookError(f"{book.module} has no element named {name}")
    return only


def _app_for(raw: Any, repo: str, cwd: Path) -> tuple[str | None, dict[str, str]]:
    apps = parse_apps(raw, cwd, repo)
    return apps.get(repo), apps


def _read(args: argparse.Namespace, root: Path) -> int | None:
    cwd = Path.cwd()
    here = books.repository_folder(cwd)
    library = open_library(root)
    if args.command in ("up", "down"):
        repository = args.target or here
        copy_name = getattr(args, "copy", "")
        if args.command == "up":
            return up(library, repository, fresh=args.fresh, copy_name=copy_name)
        outcome = unified_stack.down(library.root, copy_name=_copy_name(copy_name), code=Path.cwd())
        if not outcome.ok:
            raise StackError(outcome.message)
        return 0
    if args.command == "search":
        modules = [args.service] if args.service else library.siblings(here)
        known = [each for each in modules if is_new_form(book_folder(library.root, each) / "service.py")]
        return search(library, known, args.term, args.kind) if known else None
    if args.command == "cases":
        modules = [args.target] if args.target else library.siblings(here)
        if not modules:
            raise BookError(f"no book of {here} is in the new form")
        if not modules[0].startswith("services."):
            raise BookError(f"cases takes a book such as {(library.siblings(here) or ['services.shop.api'])[0]}, not {modules[0]}: `--changed {modules[0]}` keeps the cases of one element")
        repo = modules[0].split(".")[1]
        app, apps = _app_for(getattr(args, "app", None), repo, cwd)
        return cases(
            library, modules, args.changed, since=args.since, app=app,
            summary_only=bool(getattr(args, "summary", False)),
            show_summary=args.target is None and not args.changed and not args.since,
            apps=apps,
        )
    if args.command == "migrate":
        mod = getattr(args, "service", None)
        all_flag = bool(getattr(args, "all", False))
        if all_flag or (mod and is_new_form(book_folder(library.root, mod) / "service.py")):
            repo = migration.repository_of(mod) if mod else here
            _, apps = _app_for(getattr(args, "app", None), repo, cwd)
            return migration.migrate(library, mod, all_repo=all_flag, repository=repo, apps=apps, plan_file=args.plan)
        return None
    if args.command == "check" and not getattr(args, "service", None):
        repo = here if library.siblings(here) else None
        _, apps = _app_for(getattr(args, "app", None), repo or "", cwd)
        if repo is None and not any(library.siblings(p.name) for p in (root / "services").iterdir() if p.is_dir()):
            return None
        return check_project(library, apps, strict=bool(getattr(args, "strict", False)), repository=repo, before_build=args.before_build)
    if args.command in ("files", "pages"):
        return None
    if args.command == "affected" and not getattr(args, "service", None):
        mods = library.siblings(here)
        if not mods:
            return None
        app, apps = _app_for(getattr(args, "app", None), here, cwd)
        return affected(library, [library.book(m) for m in mods], app=app, since=args.since, story=getattr(args, "story", None), out=args.out, apps=apps)
    module = getattr(args, "service", None)
    if not module or not is_new_form(book_folder(library.root, module) / "service.py"):
        return None
    if unread_flags := [f"--{flag}" for flag in UNREAD.get(args.command, ()) if getattr(args, flag, None)]:
        raise BookError(f"{module} is in the new form, whose `{args.command}` takes no {', '.join(unread_flags)}")
    book = library.book(module)
    app, apps = _app_for(getattr(args, "app", None), book.repository, cwd)
    verbs: dict[str, Callable[[], int]] = {
        "run": lambda: play(library, book, only=_named(book, [*args.only, *(args.journey or ())]),
                            skip=tuple(args.skip_journey or ()), fresh=args.fresh_data,
                            copy_name=getattr(args, "copy", ""), out=getattr(args, "out", None),
                            cells_file=getattr(args, "cells", None),
                            append_qa=bool(getattr(args, "append_qa", False))),
        "check": lambda: check(library, book, stack_of, app, before_build=args.before_build),
        "explain": lambda: explain(library, book, args.name),
        "stale": lambda: stale(book, app or ".", library=library, apps=apps,
                               since=getattr(args, "since", None), story=getattr(args, "story", None)),
        "stamp": lambda: stamp(book, app or ".", args.elements, audited=args.audited, library=library, apps=apps),
        "verified": lambda: verified(book, app or ".", story=getattr(args, "story", None), library=library, apps=apps),
        "missing": lambda: max(missing(book, app or ".", args.under), untaken(library, book)),
        "affected": lambda: affected(library, [book], app=app, since=args.since, story=getattr(args, "story", None),
                                     out=args.out, single_book=book, apps=apps),
        "cells": lambda: cells_command(library, book, app=app or ".", since=getattr(args, "since", None),
                                       story=getattr(args, "story", None)),
        "scenarios": lambda: scenarios(library, book, write=bool(getattr(args, "write", False))),
        "index": lambda: index_command(book),
        "decisions": lambda: decisions_command(book, story=getattr(args, "story", None), element=getattr(args, "element", None),
                                               unexplained=bool(getattr(args, "unexplained", False)), kind=getattr(args, "kind", None)),
    }
    if args.command not in verbs:
        raise BookError(f"{module} is in the new form, which has no `{args.command}` yet. It has {', '.join(verbs)}, up, down")
    return verbs[args.command]()


def unwrap_legacy(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """Normalize repeatable `--app` and optional `service` before legacy old-form book commands run."""
    if isinstance(getattr(args, "app", None), list):
        args.app = args.app[-1] if args.app else None
    if args.command in ("stale", "verified", "stamp", "affected") and not getattr(args, "app", None):
        parser.error(f"{args.command} requires --app")
    if args.command in ("check", "affected", "migrate") and not getattr(args, "service", None):
        parser.error(f"{args.command} requires a service module")


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a book in the new form, or None when the old commands answer."""
    sys.dont_write_bytecode = True
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    try:
        return _read(args, Path(root))
    except (BookError, StackError) as refused:
        print(f"error: {refused}", file=sys.stderr)
        return 2
