"""Declaration-level STAMPS with cross-book contract propagation and story-scoped verification."""

from __future__ import annotations

import ast
import hashlib
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from functools import partial
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books as repo_books
from ostler.book.codereach import CodeReach
from ostler.book.codeunits import language_of
from ostler.book.dartunits import only_links
from ostler.book.mentions import TESTS
from ostler.book.sources import git
from ostler.book.stamps import read_pointer
from ostler.servicebook import words
from ostler.servicebook.conditions import validators_of
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.stamp_cache import StampCache, kept_files
from ostler.servicebook.stamp_scope import Scope
from ostler.servicebook.states import From, declared

STAMPS = "STAMPS"
DIGITS = 8


@dataclass(frozen=True)
class Mark:
    element: str
    digest: str
    source: str
    commit: str = ""


def parse_apps(raw: str | Sequence[str] | None, cwd: Path, default_repo: str = "") -> dict[str, str]:
    """Resolve repo -> checkout path map from workspace discovery plus repeatable `--app [repo=]path`."""
    found = {repo: str(path) for repo, path in repo_books.book_checkouts(cwd).items()}
    items = [raw] if isinstance(raw, str) else list(raw or ())
    for item in items:
        if "=" in item:
            repo, _, path = item.partition("=")
            found[repo.strip()] = path.strip()
        elif default_repo:
            found[default_repo] = item
    return repo_books.by_folder(found)


def pointers(element: Any) -> list[str]:
    said = getattr(element, "source", None) if isinstance(element, type) else None
    whole = [said] if isinstance(said, str) and said else list(said) if isinstance(said, (tuple, list)) else []
    decl_codes = [p for each in declared(element).values() for p in each.code]
    val_codes = [p for val in validators_of(element).values() for p in val.code]
    return list(dict.fromkeys([*whole, *decl_codes, *val_codes]))


def declaration_entries(
    book: Book,
    name: str,
    element: Any,
    library: Library | None = None,
) -> list[tuple[str, str, bool]]:
    """Every `(label, pointer, is_upstream)` row for one element (`Element` and `Element.decl`)."""
    rows: list[tuple[str, str, bool]] = []
    if not isinstance(element, type):
        return rows
    said = getattr(element, "source", None)
    whole = [said] if isinstance(said, str) and said else list(said) if isinstance(said, (tuple, list)) else []
    for ptr in whole:
        rows.append((name, ptr, False))
    for dname, decl in declared(element).items():
        for ptr in decl.code:
            label = f"{name}.{dname}" if book.service.format >= 1 else name
            rows.append((label, ptr, False))
        if library is not None and isinstance(decl, From):
            target = library.find(decl.element)
            if isinstance(target, type) and issubclass(target, words.Operation):
                home = library.home(target)
                if home is not book:
                    rows.append((f"{name}.{dname}", f"{home.module}::{target.__name__}", True))
    for vname, val in validators_of(element).items():
        for ptr in val.code:
            rows.append((f"{name}.{vname}", ptr, False))
    if issubclass(element, (words.Screen, words.Frame)):
        for pname, part in element.parts().items():
            for ptr in part.code:
                rows.append((f"{name}.{pname}", ptr, False))
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str, bool]] = []
    for label, ptr, is_up in rows:
        if (label, ptr) not in seen:
            seen.add((label, ptr))
            unique.append((label, ptr, is_up))
    return unique


def code_of(book: Book, app: str, *, cache: StampCache | None = None) -> CodeReach:
    if cache is not None:
        return cache.code_for(book, app, pointers)
    return CodeReach(app, "HEAD", book.service.ignore, kept_files(book, pointers))


def _element_source(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            start = min((d.lineno for d in node.decorator_list), default=node.lineno)
            end = node.end_lineno or node.lineno
            lines = text.splitlines()
            return "\n".join(lines[start - 1 : end])
    return text


def _upstream_digest(up_book: Book, up_name: str, *, cache: StampCache | None = None) -> str:
    element = up_book.elements.get(up_name)
    if element is None:
        raise BookError(f"{up_book.module} has no element named {up_name}")
    kept = cache.kept_for(up_book, marks_kept) if cache is not None else marks_kept(up_book)
    parts = [_element_source(up_book.file(element), up_name)]
    for mark in sorted(kept.values(), key=lambda m: (m.element, m.source)):
        if mark.element == up_name or mark.element.startswith(f"{up_name}."):
            parts.append(f"{mark.element}:{mark.digest}:{mark.source}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:DIGITS]


def _upstream_is_stale(up_book: Book, up_name: str, up_app: str, *, cache: StampCache | None = None) -> bool:
    key = (up_book.module, up_name, up_app)
    if cache is not None and key in cache.upstream_stale:
        return cache.upstream_stale[key]
    kept = cache.kept_for(up_book, marks_kept) if cache is not None else marks_kept(up_book)
    if not kept:
        result = True
    else:
        now, _ = marks_now_full(up_book, up_app, cache=cache)
        result = any(
            (saved := kept.get((label, ptr))) is None or saved.digest != mark.digest
            for (label, ptr), (mark, _) in now.items()
            if label == up_name or label.startswith(f"{up_name}.")
        )
    if cache is not None:
        cache.upstream_stale[key] = result
    return result


def marks_now_full(
    book: Book,
    app: str,
    *,
    library: Library | None = None,
    apps: Mapping[str, str] | None = None,
    cache: StampCache | None = None,
) -> tuple[dict[tuple[str, str], tuple[Mark, set[str]]], dict[str, list[str]]]:
    """Compute current local and upstream marks, plus `unchecked` and `stale_upstream` diagnostics."""
    active = cache if cache is not None else StampCache()
    cache_key = (book.module, app, library is not None)
    if cache_key in active.marks:
        return active.marks[cache_key]
    code, head = code_of(book, app, cache=active), active.head_for(app)
    found: dict[tuple[str, str], tuple[Mark, set[str]]] = {}
    issues: dict[str, list[str]] = {"unchecked": [], "stale_upstream": []}
    app_map = dict(apps or {})
    app_map.setdefault(book.repository, app)
    for name, element in book.elements.items():
        for label, pointer, is_up in declaration_entries(book, name, element, library):
            if not is_up:
                reached = read_pointer(code, pointer)
                if not reached.found:
                    raise BookError(f"{label} points at {pointer}, which does not exist")
                found[label, pointer] = Mark(label, reached.digest[:DIGITS], pointer, head), reached.files
                continue
            assert library is not None
            up_mod, _, up_name = pointer.partition("::")
            up_book = library.book(up_mod)
            digest = _upstream_digest(up_book, up_name, cache=active)
            if up_book.vendor:
                found[label, pointer] = Mark(label, digest, pointer, ""), set()
                continue
            up_app = app_map.get(up_book.repository)
            if not up_app:
                if up_book.repository not in issues["unchecked"]:
                    issues["unchecked"].append(up_book.repository)
                found[label, pointer] = Mark(label, digest, pointer, ""), set()
                continue
            up_head = active.head_for(up_app)
            if _upstream_is_stale(up_book, up_name, up_app, cache=active):
                issues["stale_upstream"].append(f"{label} -> {pointer}")
            found[label, pointer] = Mark(label, digest, pointer, up_head), set()
    active.marks[cache_key] = (found, issues)
    return found, issues


def marks_now(book: Book, app: str) -> dict[tuple[str, str], tuple[Mark, set[str]]]:
    return marks_now_full(book, app)[0]


def marks_kept(book: Book) -> dict[tuple[str, str], Mark]:
    file = book.folder / STAMPS
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    rows = [_row(line.split()) for line in lines if line.strip()]
    return {(mark.element, mark.source): mark for mark in rows}


def _row(words_list: list[str]) -> Mark:
    if len(words_list) == 3:
        return Mark(*words_list)
    element, digest, commit, source = words_list
    return Mark(element, digest, source, "" if commit == "-" else commit)


@dataclass(frozen=True)
class Unread:
    base: str
    head: str
    elements: list[str]
    files: list[str]
    unchecked: list[str] = field(default_factory=list)
    stale_upstream: list[str] = field(default_factory=list)


def _since(app: str, base: str, files: set[str] | list[str], cache: StampCache) -> str:
    if base and not cache.holds_commit(app, base):
        return f"(read at {base}, which this checkout does not hold)"
    commits = cache.commits_for(app, base, files)
    return f"({len(commits)} commits: {', '.join(commits)})"


def _sources(book: Book, app: str, under: list[str]) -> tuple[list[str], dict[str, str]]:
    folders = under or [book.service.app or "."]
    tracked = [path for path in git(app, "ls-files", "--", *folders).splitlines() if language_of(path) and not TESTS.search(path) and not only_links(app, path)]
    return tracked, {path: next((each for each in book.service.ignore if fnmatch(path, each)), "") for path in tracked}


def unread(
    book: Book,
    app: str,
    *,
    library: Library | None = None,
    apps: Mapping[str, str] | None = None,
    cache: StampCache | None = None,
) -> Unread:
    active = cache if cache is not None else StampCache()
    kept = active.kept_for(book, marks_kept)
    now, issues = marks_now_full(book, app, library=library, apps=apps, cache=active)
    changed = [(mark, files) for key, (mark, files) in now.items() if key in kept and kept[key].digest != mark.digest]
    bases = [kept[mark.element, mark.source].commit for mark, _ in changed]
    named = [base for base in dict.fromkeys(bases) if base] or [base for base in dict.fromkeys(mark.commit for mark in kept.values()) if base]
    known = [base for base in named if active.holds_commit(app, base)]
    base = max(known, key=lambda each: len(active.commits_for(app, each, ()))) if known else ""
    elements: list[str] = []
    for key, (mark, files) in now.items():
        if key not in kept:
            elements += [f"- {mark.element}: {mark.source} {_since(app, base, files, active)}", "    never read: no stamp"]
    for mark, files in changed:
        read = kept[mark.element, mark.source].commit
        elements += [f"- {mark.element}: {mark.source} {_since(app, read, files, active)}", *(f"    changed {path}" for path in active.moved_among(app, read, files))]
    for item in issues["stale_upstream"]:
        elements.append(f"- {item}: upstream element is stale in its own book")
    reached = {path for _, files in now.values() for path in files}
    tracked, left = _sources(book, app, [])
    moved = set(git(app, "diff", "--name-only", "--relative", f"{base}..HEAD").splitlines()) if base else set(tracked if named else ())
    base = base or next(iter(named), "")
    files = [f"- {path} {_since(app, base, [path], active)}" for path in tracked if path in moved and path not in reached and not left[path]]
    head = next((m.commit for m, _ in now.values() if m.commit), "")
    return Unread(base, head, elements, files, issues["unchecked"], issues["stale_upstream"])


def stale(
    book: Book, app: str, *, library: Library | None = None, apps: Mapping[str, str] | None = None,
    cache: StampCache | None = None, since: str | None = None, story: str | None = None,
) -> int:
    if book.vendor:
        print(f"{book.module} has no code to compare: a play of the books that call it shows whether it holds")
        return 0
    if not (book.folder / STAMPS).is_file():
        print(f"{book.module} is not verified: stamp it with `stamp {book.module} --app {app} --audited` once every element is read")
        return 2
    if story or since:
        return _scoped_stale(book, app, story=story, since=since, library=library, apps=apps, cache=cache)
    told = unread(book, app, library=library, apps=apps, cache=cache)
    for repo in told.unchecked:
        print(f"STAMPS: unchecked (repo {repo} not provided)")
    if not told.elements and not told.files:
        print(f"{book.module} is current")
        return 0
    print(f"verified at {told.base}, app at {told.head}")
    _print_sections(told.elements, told.files)
    return 1


def _print_sections(elements: list[str], files: list[str]) -> None:
    print("\n## Stale elements")
    print("".join(f"{line}\n" for line in elements), end="")
    print("\n## Changed files no element names")
    print("".join(f"{line}\n" for line in files), end="")


def _matches_read(label: str, read: list[str]) -> bool:
    return any(label == item or label.startswith(f"{item}.") for item in read)


def stamp(
    book: Book,
    app: str,
    read: list[str],
    *,
    audited: bool,
    library: Library | None = None,
    apps: Mapping[str, str] | None = None,
) -> int:
    if book.vendor:
        return stale(book, app, library=library, apps=apps)
    now, issues = marks_now_full(book, app, library=library, apps=apps)
    known_labels = {label for label, _ in now}
    for item in read:
        root_name = item.partition(".")[0]
        if root_name not in book.elements and item not in known_labels:
            raise BookError(f"{book.module} has no element or declaration named {item}")
    if issues["stale_upstream"]:
        blocked = [s for s in issues["stale_upstream"] if audited or _matches_read(s.partition(" -> ")[0], read)]
        if blocked:
            raise BookError("cannot stamp over stale upstream dependencies:\n" + "\n".join(f"  - {b}" for b in blocked))
    kept = marks_kept(book)
    marks = [mark if audited or _matches_read(mark.element, read) else kept.get(key) for key, (mark, _) in now.items()]
    rows = [mark for mark in marks if mark is not None]
    widest = max((len(mark.element) for mark in rows), default=0)
    text = "".join(f"{mark.element:<{widest}}  {mark.digest}  {mark.commit or '-'}  {mark.source}\n" for mark in rows)
    (book.folder / STAMPS).write_text(text, encoding="utf-8")
    left = len(marks) - len(rows)
    print(f"{book.module}: {len(rows)} stamped, {left} never read")
    return 0


def verified(
    book: Book, app: str, *, story: str | None = None, library: Library | None = None, apps: Mapping[str, str] | None = None,
) -> int:
    if book.vendor:
        return stale(book, app, library=library, apps=apps)
    fmt = book.service.format
    if fmt <= words.CURRENT_FORMAT - 2:
        print(f"{book.module} is at format={fmt} (current is {words.CURRENT_FORMAT}): run `ostler book migrate`")
        return 1
    if story is not None:
        if fmt == words.CURRENT_FORMAT - 1:
            print(f"warning: {book.module} is at format={fmt} (current is {words.CURRENT_FORMAT}); run `ostler book migrate`", file=sys.stderr)
        return _scoped_stale(book, app, story=story, library=library, apps=apps)
    cache = StampCache()
    code = stale(book, app, library=library, apps=apps, cache=cache)
    if code != 0:
        return code
    told = unread(book, app, library=library, apps=apps, cache=cache)
    if told.unchecked:
        print(f"{book.module}: full verified blocks on absent upstream repos: {', '.join(told.unchecked)}")
        return 1
    if fmt < words.CURRENT_FORMAT:
        print(f"{book.module} is at format={fmt} (current is {words.CURRENT_FORMAT}): run `ostler book migrate` before full verified")
        return 1
    return 0


def _scoped_stale(
    book: Book, app: str, *, story: str | None = None, since: str | None = None,
    library: Library | None = None, apps: Mapping[str, str] | None = None, cache: StampCache | None = None,
) -> int:
    active = cache if cache is not None else StampCache()
    scope = Scope(story, since, partial(marks_now_full, cache=active), partial(active.kept_for, loader=marks_kept), partial(kept_files, pointers_fn=pointers))
    changed_files = scope.work(app, since).files
    kept = active.kept_for(book, marks_kept)
    now, issues = marks_now_full(book, app, library=library, apps=apps, cache=active)
    tracked, left = _sources(book, app, [])
    scoped_tracked = [p for p in tracked if p in changed_files and not left[p]]
    reached = {path for _, files in now.values() for path in files}
    unreached = [p for p in scoped_tracked if p not in reached]
    app_map = {book.repository: app, **(apps or {})}
    moved = scope.upstream(now, library, app, app_map) if library is not None else set()
    owed = scope.owes(book, app, since)
    stale_items: list[str] = []
    for key, (mark, _) in now.items():
        if key not in owed and mark.source not in moved:
            continue
        saved = kept.get(key)
        if saved is None or saved.digest != mark.digest:
            stale_items.append(f"- {mark.element}: {mark.source}")
    stale_items.extend(f"- {s}: upstream stale" for s in issues["stale_upstream"] if s.partition(" -> ")[2] in moved)
    label = f"story {story}" if story else f"since {since}"
    if not stale_items and not unreached:
        print(f"{book.module}: {label} is current")
        return 0
    print(label)
    _print_sections(stale_items, [f"- {path}" for path in unreached])
    return 1


def missing(book: Book, app: str, under: list[str]) -> int:
    """List the tracked source files of the service that no element reaches through its code, and that no pattern of the service leaves out."""
    if book.vendor:
        return stale(book, app)
    tracked, left = _sources(book, app, under)
    reached = {path for _, files in marks_now(book, app).values() for path in files}
    unnamed = [path for path in tracked if path not in reached and not left[path]]
    print("## Files no element names")
    print("".join(f"- {path}\n" for path in unnamed), end="")
    print("\n## Left out by the book")
    for pattern in book.service.ignore:
        print(f"- {pattern}: {sum(1 for path in tracked if left[path] == pattern)} files")
    return 1 if unnamed else 0
