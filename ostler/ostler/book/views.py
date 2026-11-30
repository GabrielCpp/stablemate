"""A view: a page of the company, team or product book that rests on elements of service books. Its `pins:` header line
names them, each as `<book module>:<Class>`. The file `<slug>.pins` beside the page keeps what `explain` said of each one
when the page was last stamped. A view is stale when an element says something else now, is gone, or was never stamped."""

from __future__ import annotations

import contextlib
import difflib
import io
import os
from argparse import Namespace
from dataclasses import dataclass

from ostler.book.pages import Page

MARK = "== "
SUFFIX = ".pins"
STALE = "STALE "
GONE = "is gone"
DIFF_HEADS = ("---", "+++", "@@")


@dataclass(frozen=True)
class Said:
    """What a book says of one pinned element now, or the fault that keeps it from saying anything."""

    text: str = ""
    fault: str = ""


def kept_at(page: Page) -> str:
    return os.path.join(page.level.folder, f"{page.slug}{SUFFIX}")


def stated(pin: str) -> Said:
    from ostler.book.cli import load
    from ostler.book.search import cmd_explain

    module, _, name = pin.partition(":")
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            _ = cmd_explain(load(module), Namespace(service=module, name=name))
    except SystemExit:
        return Said(fault=GONE)
    except Exception as broken:
        return Said(fault=f"is in a book that does not load: {type(broken).__name__}: {broken}")
    return Said(said.getvalue().strip("\n"))


def kept(page: Page) -> dict[str, str]:
    """What each pin said when the page was last stamped."""
    path = kept_at(page)
    if not os.path.isfile(path):
        return {}
    found: dict[str, list[str]] = {}
    pin = ""
    with open(path, encoding="utf-8") as f:
        for row in f.read().splitlines():
            if row.startswith(MARK):
                pin = row[len(MARK):]
                found[pin] = []
            elif pin:
                found[pin].append(row)
    return {pin: "\n".join(rows).strip("\n") for pin, rows in found.items()}


def stamp(page: Page) -> list[str]:
    """Keep what each pinned element says now beside the page. Returns one line per pin that says nothing, and keeps nothing
    when there is one."""
    now = {pin: stated(pin) for pin in page.pins}
    refused = [f"no book has {pin}" if said.fault == GONE else f"{pin} {said.fault}" for pin, said in now.items() if said.fault]
    if refused:
        return refused
    with open(kept_at(page), "w", encoding="utf-8") as f:
        _ = f.write("".join(f"{MARK}{pin}\n{said.text}\n\n" for pin, said in now.items()))
    return []


def moved(page: Page) -> list[str]:
    """One line per pin that no longer says what the page was stamped on, with the lines that changed under it."""
    before = kept(page)
    lines: list[str] = []
    for pin in page.pins:
        now = stated(pin)
        if now.fault:
            lines.append(f"  {pin} {now.fault}")
        elif pin not in before:
            lines.append(f"  {pin} was never stamped")
        elif now.text != before[pin]:
            lines.append(f"  {pin} says something else:")
            changed = difflib.unified_diff(before[pin].splitlines(), now.text.splitlines(), lineterm="", n=0)
            lines.extend(f"    {row}" for row in changed if not row.startswith(DIFF_HEADS))
    return lines


def blocks(pages: list[Page]) -> list[str]:
    """One block per stale view: its path, then what `moved` says of it."""
    found: list[str] = []
    for page in pages:
        lines = moved(page)
        if lines:
            found.extend([f"{STALE}{page.path}", *lines])
    return found


def cmd_stamp(pages: list[Page], named: str) -> int:
    chosen = [page for page in pages if named in (page.slug, page.path, page.path.removesuffix(".md"))]
    if len(chosen) != 1:
        held = ", ".join(page.path for page in chosen) or "none"
        raise SystemExit(f"ostler book pages --stamp takes one page, and {named!r} names {held}")
    page = chosen[0]
    if not page.pins:
        raise SystemExit(f"{page.path} has no pins: line, so it rests on no element")
    refused = stamp(page)
    for line in refused:
        print(f"{page.path}: {line}")
    if refused:
        return 1
    print(f"stamped {page.path}: {len(page.pins)} pins")
    return 0


def cmd_stale(pages: list[Page]) -> int:
    views = [page for page in pages if page.pins]
    found = blocks(views)
    stale = sum(1 for line in found if line.startswith(STALE))
    if found:
        print("\n".join(found))
    print(f"{len(views)} views, {stale} stale")
    return 1 if stale else 0
