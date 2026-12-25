"""The book searched without running it: `index` writes what `search` finds in one service to a file in
the user cache, and `search` reads those files as text."""

from __future__ import annotations

import hashlib
import importlib
import os
import re
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import base_cache, books
from ostler.book.search import Item, items

CACHE_FOLDER = "book-index-2"
ESCAPED = re.compile(r"\\(.?)", re.DOTALL)
LOWERS_TO_ASCII = ("\u0130".encode(), "\u212a".encode())


@dataclass(frozen=True)
class Entry:
    kind: str
    name: str
    address: str
    lines: tuple[str, ...]
    reach: str = ""


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", " ").replace("\r", " ")


def unescape(text: str) -> list[str]:
    if "\\" not in text:
        return [text]
    return ESCAPED.sub(lambda found: "\n" if found.group(1) == "n" else found.group(1), text).split("\n")


def render(found: list[Item]) -> str:
    rows = ["\t".join((i.kind, escape(i.name), escape(i.address), escape("\n".join(i.lines)), *((escape(i.reach),) if i.reach else ()))) for i in found]
    return "".join(row + "\n" for row in rows)


def rows_naming(data: bytes, words: Sequence[str]) -> list[str]:
    """The rows that hold one of the words, found without decoding the rows that hold none."""
    plain = words and all(word.isascii() and "\\" not in word for word in words)
    if not plain or any(letter in data for letter in LOWERS_TO_ASCII):
        return data.decode().split("\n")
    lowered = data.lower()
    starts: set[int] = set()
    for word in words:
        sought = word.encode()
        at = lowered.find(sought)
        while at != -1:
            starts.add(lowered.rfind(b"\n", 0, at) + 1)
            end = lowered.find(b"\n", at)
            at = lowered.find(sought, end) if end != -1 else -1
    return [data[start : end if (end := data.find(b"\n", start)) != -1 else len(data)].decode() for start in sorted(starts)]


def parse(text: str | bytes, words: Sequence[str] = ()) -> list[Entry]:
    """Every entry of an index text, or with `words` at least every entry a search for them can hit."""
    out: list[Entry] = []
    for row in rows_naming(text.encode() if isinstance(text, str) else text, words):
        if not row:
            continue
        kind, name, address, body, *rest = row.split("\t", 4)
        out.append(Entry(kind, name, address, tuple(unescape(body)), rest[0] if rest else ""))
    return out


def package_dir(module: str) -> str:
    return os.path.dirname(importlib.import_module(module).__file__ or "")


def build(service: Any, module: str) -> str:
    return render(items(service, module))


def cache_path(directory: str) -> str:
    key = hashlib.sha256(str(Path(directory).resolve()).encode()).hexdigest()[:16]
    return str(base_cache.cache_root() / CACHE_FOLDER / f"{key}.tsv")


def store(path: str, text: str) -> bool:
    before = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            before = f.read()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return before != text


def write(service: Any, module: str) -> tuple[str, bool]:
    path = cache_path(package_dir(module))
    return path, store(path, build(service, module))


def newest(directory: str) -> float:
    latest = 0.0
    for here, names, files in os.walk(directory):
        names[:] = [n for n in names if n != "__pycache__"]
        latest = max(latest, os.path.getmtime(here))
        for name in files:
            if name.endswith((".py", ".md")):
                latest = max(latest, os.path.getmtime(os.path.join(here, name)))
    return latest


def stale(directory: str) -> bool:
    path = cache_path(directory)
    return not os.path.exists(path) or os.path.getmtime(path) < newest(directory)


def book_root(start: str) -> str:
    return str(books.book_home(Path(start)))


def text_of(root: str, name: str) -> str:
    """The index text of one book, read from the user cache, or built by importing the book when the cache is stale."""
    directory = os.path.join(root, *name.split("."))
    if not stale(directory):
        with open(cache_path(directory), encoding="utf-8") as f:
            return f.read()
    from ostler.servicebook.loading import Library, is_new_form

    from ostler.layered.shelf import is_layered

    if is_layered(Path(directory)):
        from ostler.layered.telling import index_text

        text = index_text(Path(directory), name)
    elif is_new_form(Path(directory) / "service.py"):
        from ostler.servicebook.verbs import build_index

        text = build_index(Library(Path(root)).book(name))
    else:
        from ostler.book.cli import load

        text = build(load(name), name)
    try:
        store(cache_path(directory), text)
    except OSError:
        pass
    return text


def entries_of(root: str, name: str, words: Sequence[str] = ()) -> list[Entry]:
    return parse(text_of(root, name), words)


def book_modules(start: str) -> tuple[str, list[str], list[str]]:
    """The book root of `start`, the service books it reads, and the flat books it skips."""
    root = book_root(start)
    package = books.service_package(Path(start))
    flat = flat_books(root)
    skipped = {f"services.{name}" for name in flat}
    return root, [n for n in services_of(root, package) if n not in skipped], flat


def folders(base: str) -> list[str]:
    if not os.path.isdir(base):
        return []
    return [n for n in sorted(os.listdir(base)) if os.path.isdir(os.path.join(base, n)) and not n.startswith((".", "_"))]


def services_of(root: str, package: str = "services") -> list[str]:
    """Every book under the package: a folder that holds a service.py, at most three folders below services/."""
    base = os.path.join(root, *package.split("."))
    found: list[str] = []
    for name in folders(base):
        module = f"{package}.{name}"
        if os.path.isfile(os.path.join(base, name, "service.py")):
            found.append(module)
        elif module.count(".") < 3:
            found += services_of(root, module)
    return found


def flat_books(root: str) -> list[str]:
    if not books.namespaced(Path(root)):
        return []
    base = os.path.join(root, "services")
    return [name for name in folders(base) if os.path.isfile(os.path.join(base, name, "service.py"))]


def moved_hint(name: str, package: str) -> str:
    parts = package.split(".")
    repo = parts[1] if len(parts) == 2 else "<repo>"
    return (
        f"services/{name} is a book at the old flat place; move it into its repository's folder with "
        f"`ostler book move {name} --repo {repo}` ({books.MOVE_GUIDE})"
    )


def flat_name_of(module: str, flat: list[str]) -> str | None:
    parts = module.split(".")
    name = parts[2] if len(parts) >= 3 else parts[1] if len(parts) == 2 else ""
    return name if name in flat else None


def cmd_index(service: Any, args: Any) -> int:
    path, changed = write(service, args.service)
    print(f"{path}: {'changed' if changed else 'unchanged'}")
    return 0


BOOK_ROOTS = "books,pages"


def flat_hits(graph: Any, root: str, args: Any) -> list[dict]:
    """A book still at the old flat place stays out of the index, so a search that names it reads it with the pages in memory."""
    from ostler import textindex, textrows, textsources

    if root not in sys.path:
        sys.path.insert(0, root)
    rows = textrows.book_rows(args.service, entries_of(root, args.service))
    rows += [row for doc in textsources.documents(graph, {textsources.PAGES}, textindex.say)
             for row in textrows.document_rows(graph, doc)]
    return textindex.search_rows(rows, args.term, etype=args.kind, root=BOOK_ROOTS, limit=BOOK_LIMIT)
BOOK_LIMIT = 20


def cmd_search_book(args: Any) -> int:
    """`ostler search --root books,pages`, kept under its old name: it names a flat book's move and refuses an unknown service first."""
    from ostler import index as index_mod
    from ostler import textanswers, textindex
    from ostler.model import load as load_graph

    root, names, flat = book_modules(os.getcwd())
    package = books.service_package(Path(os.getcwd()))
    for name in flat:
        print(f"skipped services.{name}: {moved_hint(name, package)}", file=sys.stderr)
    if args.service:
        names = [args.service]
    for name in names:
        if not os.path.isdir(os.path.join(root, *name.split("."))):
            hint = flat_name_of(name, flat)
            raise SystemExit(f"no service {name!r} under {root}" + (f"; {moved_hint(hint, package)}" if hint else ""))
    graph = load_graph(Path(os.getcwd()), plans=False)
    with index_mod.session(graph.root):
        if args.service in {f"services.{name}" for name in flat}:
            hits = flat_hits(graph, root, args)
        else:
            hits = textanswers.search(graph, args.term, etype=args.kind, root=BOOK_ROOTS, limit=BOOK_LIMIT,
                                    service=args.service)
    for line in textindex.render(hits):
        print(line)
    if not hits:
        print(f"nothing in {args.service or 'the book'} says {args.term!r}" + (f" as a {args.kind}" if args.kind else ""))
    return 0 if hits else 1
