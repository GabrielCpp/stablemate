"""What a code change leaves to read in a book, and the two records of what was read: the verified commit and the stamp of each claim."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ostler.book.change import story_window
from ostler.book.codereach import changed_symbols
from ostler.book.codeunits import language_of
from ostler.book.decisions import load as load_decisions
from ostler.book.service import Service
from ostler.book.sources import Report, Window, changed_since, file_of, git, head_of, ignored, no_code, stale
from ostler.book.stamps import Claims, advance, load_stamps, read_claims, save_stamps


def traced(service: Service[Any], args: argparse.Namespace, package_dir: str) -> Report | None:
    """What changed in the app since the book was last verified, or None where the service declares no app."""
    if service.app is None:
        print(f"{service.name} declares no app")
        return None
    since = getattr(args, "since", None)
    story = getattr(args, "story", None)
    if not story:
        return stale(service, args.app, package_dir, since)
    window = story_window(args.app, story, since, service.app.roots)
    if window is None:
        print(f"no commit reachable from HEAD{f' after {since}' if since else ''} in {args.app} carries the trailer 'Story: {story}'")
        return None
    return stale(service, args.app, package_dir, since, window=window)


def claims_of(service: Service[Any], app_root: str, package_dir: str) -> Claims | None:
    """Every claim of a stamped book against the app's HEAD, or None for a book no audit has stamped."""
    stamps = load_stamps(package_dir)
    return None if stamps is None else read_claims(service, app_root, stamps)


def leave_unreached(found: Report, claims: Claims, service: Service[Any], app_root: str, window: Window | None = None) -> None:
    """Set the changed code no claim answers for: the symbols no claim reaches, and the files where none is reached."""
    if service.app is None or found.verified is None:
        return
    found.unnamed, found.functions, found.beside = {}, {}, {}
    files = {file_of(name) for name in claims.reached}
    for path, commits in changed_since(service, app_root, found.verified, window.commits if window else None).items():
        if any(path == taken or path.startswith(f"{taken}/") for taken in claims.whole):
            continue
        if language_of(path) is None:
            found.unnamed[path] = commits
            continue
        old, new = window.spans.get(path, (found.verified, "HEAD")) if window else (found.verified, "HEAD")
        left = [name for name in changed_symbols(app_root, path, old, new)
                if f"{path}::{name}" not in claims.reached and not ignored(f"{path}::{name}", service.app.ignore)]
        if "" in left or (left and path not in files):
            found.unnamed[path] = commits
        elif left:
            found.functions[path] = dict.fromkeys(left, commits)


def show_stale(service: Service[Any], args: argparse.Namespace, package_dir: str) -> int:
    if service.documentation is not None:
        print(no_code(service))
        return 0
    found = traced(service, args, package_dir)
    if found is None:
        return 2
    if found.verified is None:
        print("not verified: write the commit with 'verified'")
        return 2
    since = getattr(args, "since", None)
    if found.story:
        print(f"story {found.story}: {len(found.commits)} commit(s) after {found.verified}, app at {found.head}")
    else:
        print(f"{'since' if since else 'verified at'} {found.verified}, app at {found.head}")
    claims = claims_of(service, args.app, package_dir)
    scoped_files: set[str] | None = None
    if claims is not None:
        window = story_window(args.app, found.story, since, service.app.roots) if found.story and service.app else None
        if window is not None:
            scoped_files = set(window.spans.keys())
        elif since and service.app:
            scoped_files = set(changed_since(service, args.app, since).keys())
        leave_unreached(found, claims, service, args.app, window)
    unread = [claim for claim in claims.unread if scoped_files is None or claim.files & scoped_files] if claims else []
    print("\n## Stale elements")
    for claim in unread:
        print("\n".join(claim.lines()))
    for element, paths in found.stale.items() if claims is None else ():
        for path, commits in paths.items():
            coarse = " (file level)" if (element, path) in found.coarse else ""
            print(f"- {element}: {path} ({len(commits)} commits: {', '.join(commits)}){coarse}")
    print("\n## Changed files no element names")
    for path, commits in found.unnamed.items():
        print(f"- {path} ({len(commits)} commits: {', '.join(commits)})")
    print("\n## Changed functions no element names")
    for path, functions in found.functions.items():
        for function, commits in functions.items():
            print(f"- {path}::{function} ({len(commits)} commits: {', '.join(commits)})")
    print("\n## Changed beside the named symbols, functions not told apart")
    for path, (commits, names) in found.beside.items():
        print(f"- {path} ({len(commits)} commits: {', '.join(commits)}) named by {', '.join(names)}")
    print("\n## Pointers to files that no longer exist")
    for element, path in found.missing:
        print(f"- {element}: {path}")
    print("\n## Pointers to symbols that no longer exist")
    gone = [
        pair for pair in claims.gone
        if (pair[0], file_of(pair[1])) not in found.missing and (scoped_files is None or file_of(pair[1]) in scoped_files)
    ] if claims else []
    for element, pointer in gone:
        print(f"- {element}: {pointer}")
    for pointer in found.untraced:
        print(f"not traced: {pointer}")
    behind = [claim.element for claim in unread] if claims else [*found.stale]
    touched = [*behind, *(n for _, names in found.beside.values() for n in names)]
    print("\n## Decisions touching stale elements")
    for d in load_decisions(args.service):
        for element in d.elements:
            if element in touched:
                print(f"- {d.slug} (story {d.story}) via {element}")
                break
    if behind or gone or found.open or found.beside:
        return 1
    print("\nnothing stale")
    return 0


def write_verified(service: Service[Any], args: argparse.Namespace, package_dir: str) -> int:
    if service.documentation is not None:
        print(f"not stamped: {service.name} describes an outside system")
        return 0
    found = traced(service, args, package_dir)
    if found is None or service.app is None:
        return 2
    story = getattr(args, "story", None)
    claims = claims_of(service, args.app, package_dir)
    if claims is not None:
        window = story_window(args.app, story, None, service.app.roots) if story else None
        leave_unreached(found, claims, service, args.app, window)
        unread = [claim for claim in claims.unread if window is None or claim.files & window.spans.keys()]
        if unread:
            print("not verified: read these claims against the code, then name them to `stamp`")
            print("\n".join(line for claim in unread for line in claim.lines()))
            return 1
    if found.open:
        if story:
            print("not verified: name or ignore every file and function the story's commits changed, and fix every missing pointer; `stale --story` lists them")
        else:
            print("not verified: name or ignore every changed file and function, and fix every missing pointer; `stale` lists them")
        return 1
    if story:
        rest = stale(service, args.app, package_dir)
        if claims is not None:
            leave_unreached(rest, claims, service, args.app)
            if claims.unread or claims.gone:
                print(f"not stamped: the claims story {story} changed were read, and other commits left {len(claims.unread) + len(claims.gone)} claim(s) to read; `stale` lists them")
                return 0
        if rest.open:
            left = len(rest.unnamed) + sum(len(v) for v in rest.functions.values())
            print(f"not stamped: the change of story {story} is named, and other commits since {rest.verified} left {left} changed file(s) or function(s) no element names; `stale` lists them")
            return 0
    if claims is not None:
        if claims.gone:
            print("not verified: these pointers name no symbol of the code")
            print("\n".join(f"- {element}: {pointer}" for element, pointer in claims.gone))
            return 1
        save_stamps(package_dir, advance(claims, frozenset()))
    head = head_of(args.app)
    (Path(package_dir) / service.app.verified).write_text(head + "\n", encoding="utf-8")
    print(head)
    return 0


def write_stamps(service: Service[Any], args: argparse.Namespace, package_dir: str) -> int:
    if service.app is None:
        print(f"not stamped: {service.name} has no code to read")
        return 0 if service.documentation is not None else 2
    stamps = load_stamps(package_dir)
    if stamps is None and not args.audited and not args.elements:
        print("not stamped: no claim of this book was ever read; read an element against the code and name it, or pass --audited once all are read")
        return 2
    claims = read_claims(service, args.app, stamps or {})
    known = {claim.element for claim in claims.listed}
    if unknown := sorted(set(args.elements) - known):
        print(f"not stamped: no claim on this code under {', '.join(unknown)}")
        return 2
    after = advance(claims, frozenset(args.elements), everything=args.audited)
    save_stamps(package_dir, after)
    left = [claim for claim in claims.unread if not args.audited and claim.element not in args.elements]
    print(f"{len(claims.listed) - len(left)} of {len(claims.listed)} claims read at {claims.head}")
    for line in (line for claim in left for line in claim.lines()):
        print(line)
    for element, pointer in claims.gone:
        print(f"no such symbol: {element}: {pointer}")
    for path in sorted(claims.whole):
        print(f"read as a whole file: {path}")
    edited = set(git(args.app, "diff", "--name-only", "--relative", "HEAD").splitlines())
    for path in sorted(edited & {file_of(name) for name in claims.reached}):
        print(f"uncommitted, so not read: {path}")
    return 1 if left or claims.gone else 0
