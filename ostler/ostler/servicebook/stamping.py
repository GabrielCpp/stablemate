"""The mark on each element that says which version of the code it was last read against."""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from typing import Any

from ostler.book.codereach import CodeReach
from ostler.book.codeunits import language_of
from ostler.book.mentions import TESTS
from ostler.book.sources import git
from ostler.book.stamps import commits_between, read_pointer
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.states import declared

STAMPS = "STAMPS"
DIGITS = 8


@dataclass(frozen=True)
class Mark:
    element: str
    digest: str
    source: str
    commit: str = ""


def pointers(element: Any) -> list[str]:
    said = getattr(element, "source", None) if isinstance(element, type) else None
    whole = [said] if isinstance(said, str) and said else list(said) if isinstance(said, (tuple, list)) else []
    return list(dict.fromkeys([*whole, *(pointer for each in declared(element).values() for pointer in each.code)]))


def code_of(book: Book, app: str) -> CodeReach:
    kept = frozenset(pointer.partition("::")[0] for element in book.elements.values() for pointer in pointers(element))
    return CodeReach(app, "HEAD", (), kept)


def marks_now(book: Book, app: str) -> dict[tuple[str, str], tuple[Mark, set[str]]]:
    code, head = code_of(book, app), git(app, "rev-parse", "--short", "HEAD").strip()
    found: dict[tuple[str, str], tuple[Mark, set[str]]] = {}
    for name, element in book.elements.items():
        for pointer in pointers(element):
            reached = read_pointer(code, pointer)
            if not reached.found:
                raise BookError(f"{name} points at {pointer}, which does not exist")
            found[name, pointer] = Mark(name, reached.digest[:DIGITS], pointer, head), reached.files
    return found


def marks_kept(book: Book) -> dict[tuple[str, str], Mark]:
    file = book.folder / STAMPS
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    rows = [_row(line.split()) for line in lines if line.strip()]
    return {(mark.element, mark.source): mark for mark in rows}


def _row(words: list[str]) -> Mark:
    if len(words) == 3:
        return Mark(*words)
    element, digest, commit, source = words
    return Mark(element, digest, source, "" if commit == "-" else commit)


@dataclass(frozen=True)
class Unread:
    base: str
    head: str
    elements: list[str]
    files: list[str]


def _since(app: str, base: str, files: set[str] | list[str]) -> str:
    commits = commits_between(app, base, set(files)) if base else ()
    return f"({len(commits)} commits: {', '.join(commits)})"


def _sources(book: Book, app: str, under: list[str]) -> tuple[list[str], dict[str, str]]:
    folders = under or [book.service.app or "."]
    tracked = [path for path in git(app, "ls-files", "--", *folders).splitlines() if language_of(path) and not TESTS.search(path)]
    return tracked, {path: next((each for each in book.service.ignore if fnmatch(path, each)), "") for path in tracked}


def unread(book: Book, app: str) -> Unread:
    kept, now = marks_kept(book), marks_now(book, app)
    changed = [(mark, files) for key, (mark, files) in now.items() if key in kept and kept[key].digest != mark.digest]
    bases = [kept[mark.element, mark.source].commit for mark, _ in changed] or [mark.commit for mark in kept.values()]
    known = [base for base in dict.fromkeys(bases) if base]
    base = max(known, key=lambda each: len(commits_between(app, each, set()))) if known else ""
    elements: list[str] = []
    for key, (mark, files) in now.items():
        if key not in kept:
            elements += [f"- {mark.element}: {mark.source} {_since(app, base, files)}", "    never read: no stamp"]
    for mark, files in changed:
        elements += [f"- {mark.element}: {mark.source} {_since(app, kept[mark.element, mark.source].commit, files)}", *(f"    changed {path}" for path in sorted(files))]
    moved = set(git(app, "diff", "--name-only", f"{base}..HEAD").splitlines()) if base else set()
    reached = {path for _, files in now.values() for path in files}
    tracked, left = _sources(book, app, [])
    files = [f"- {path} {_since(app, base, [path])}" for path in tracked if path in moved and path not in reached and not left[path]]
    return Unread(base, now[next(iter(now))][0].commit if now else "", elements, files)


def stale(book: Book, app: str) -> int:
    if book.vendor:
        print(f"{book.module} has no code to compare: a play of the books that call it shows whether it holds")
        return 0
    if not (book.folder / STAMPS).is_file():
        print(f"{book.module} is not verified: stamp it with `stamp {book.module} --app {app} --audited` once every element is read")
        return 2
    told = unread(book, app)
    if not told.elements and not told.files:
        print(f"{book.module} is current")
        return 0
    print(f"verified at {told.base}, app at {told.head}")
    print("\n## Stale elements")
    print("".join(f"{line}\n" for line in told.elements), end="")
    print("\n## Changed files no element names")
    print("".join(f"{line}\n" for line in told.files), end="")
    return 1


def stamp(book: Book, app: str, read: list[str], *, audited: bool) -> int:
    if book.vendor:
        return stale(book, app)
    for name in read:
        if name not in book.elements:
            raise BookError(f"{book.module} has no element named {name}")
    kept = marks_kept(book)
    marks = [mark if audited or mark.element in read else kept.get(key) for key, (mark, _) in marks_now(book, app).items()]
    rows = [mark for mark in marks if mark is not None]
    widest = max((len(mark.element) for mark in rows), default=0)
    text = "".join(f"{mark.element:<{widest}}  {mark.digest}  {mark.commit or '-'}  {mark.source}\n" for mark in rows)
    (book.folder / STAMPS).write_text(text, encoding="utf-8")
    left = len(marks) - len(rows)
    print(f"{book.module}: {len(rows)} stamped, {left} never read")
    return 0


def verified(book: Book, app: str) -> int:
    return stale(book, app)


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
