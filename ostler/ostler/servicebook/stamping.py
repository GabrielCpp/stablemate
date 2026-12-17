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


def pointers(element: Any) -> list[str]:
    said = getattr(element, "source", None) if isinstance(element, type) else None
    whole = [said] if isinstance(said, str) and said else list(said) if isinstance(said, (tuple, list)) else []
    return list(dict.fromkeys([*whole, *(pointer for each in declared(element).values() for pointer in each.code)]))


def code_of(book: Book, app: str) -> CodeReach:
    kept = frozenset(pointer.partition("::")[0] for element in book.elements.values() for pointer in pointers(element))
    return CodeReach(app, "HEAD", (), kept)


def marks_now(book: Book, app: str) -> dict[tuple[str, str], tuple[Mark, set[str]]]:
    code = code_of(book, app)
    found: dict[tuple[str, str], tuple[Mark, set[str]]] = {}
    for name, element in book.elements.items():
        for pointer in pointers(element):
            reached = read_pointer(code, pointer)
            if not reached.found:
                raise BookError(f"{name} points at {pointer}, which does not exist")
            found[name, pointer] = Mark(name, reached.digest[:DIGITS], pointer), reached.files
    return found


def marks_kept(book: Book) -> dict[tuple[str, str], Mark]:
    file = book.folder / STAMPS
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    rows = [line.split(maxsplit=2) for line in lines if line.strip()]
    return {(element, source): Mark(element, digest, source) for element, digest, source in rows}


def unread(book: Book, app: str) -> list[str]:
    kept, told = marks_kept(book), []
    for key, (mark, files) in marks_now(book, app).items():
        if key not in kept:
            told.append(f"{mark.element}  {mark.source}\n    never read")
        elif kept[key].digest != mark.digest:
            recent = commits_between(app, "HEAD~1", files)
            by = f", last by {recent[0]}" if recent else ""
            told.append(f"{mark.element}  {mark.source}\n    its code changed{by}: {', '.join(sorted(files))}")
    return told


def stale(book: Book, app: str) -> int:
    if book.vendor:
        print(f"{book.module} has no code to compare: a play of the books that call it shows whether it holds")
        return 0
    told = unread(book, app)
    print("\n".join(told) if told else f"{book.module} is current")
    return 1 if told else 0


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
    text = "".join(f"{mark.element:<{widest}}  {mark.digest}  {mark.source}\n" for mark in rows)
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
    folders = under or [book.service.app or "."]
    tracked = [path for path in git(app, "ls-files", "--", *folders).splitlines() if language_of(path) and not TESTS.search(path)]
    reached = {path for _, files in marks_now(book, app).values() for path in files}
    left = {path: next((each for each in book.service.ignore if fnmatch(path, each)), "") for path in tracked}
    unnamed = [path for path in tracked if path not in reached and not left[path]]
    print("## Files no element names")
    print("".join(f"- {path}\n" for path in unnamed), end="")
    print("\n## Left out by the book")
    for pattern in book.service.ignore:
        print(f"- {pattern}: {sum(1 for path in tracked if left[path] == pattern)} files")
    return 1 if unnamed else 0
