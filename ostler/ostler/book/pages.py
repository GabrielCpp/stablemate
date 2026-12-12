"""The books above one service: prose pages, one markdown file each, at three levels. The company
book is `company/` and a team book is `teams/<team>/`, both in the artifacts dir. A repository reads the
team its agents.yml names, and the artifacts folder reads every team. The product book is
`products/<product>/` in the book root of the start, the artifacts dir or its worktree on the start's branch, or `product/` beside `services/` when the repository keeps its book. A page has a `date:` line, optional `sources:` and `status:` lines, a
blank line, then prose whose first line is its statement. A book holds its pages at its root, or sorted by feature under `features/<feature>/`, and no other folder of the book is read. A page with a `pins:` line is a view, which `ostler.book.views` keeps current."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books
from ostler._vendor.stablemate_core import config as core_config
from ostler.book import decisions
from ostler.manifest import read_manifest

LEVELS = ("company", "team", "product")
FEATURES = "features"


@dataclass(frozen=True)
class Level:
    kind: str
    name: str
    folder: str
    address: str

    @property
    def heading(self) -> str:
        return f"{self.kind} {self.name}" if self.name else self.kind


@dataclass(frozen=True)
class Page:
    slug: str
    level: Level
    date: str
    status: str
    body: str
    offset: int
    header: tuple[tuple[int, str], ...]
    pins: tuple[str, ...] = ()

    @property
    def path(self) -> str:
        return f"{self.level.address}/{self.slug}.md"

    def statement(self) -> str:
        return next((line.strip() for line in self.body.splitlines() if line.strip()), "")

    def superseded(self) -> bool:
        return self.status.lower().startswith("superseded")

    def searchable(self) -> list[tuple[int, str]]:
        return [*self.header, *((self.offset + n, text) for n, text in enumerate(self.body.splitlines(), 1))]


def team_of(root: str) -> str:
    from ostler.model import find_root

    manifest = read_manifest(find_root(Path(root)))
    return (manifest.book.team if manifest is not None else None) or ""


def product_levels(start: Path) -> list[Level]:
    if books.book_in_repo(start):
        return [Level("product", "", os.path.join(str(books.book_settings(start).folder), "product"), "product")]
    name = books.book_product(start)
    if name is not None:
        folder = books.product_folder(start)
        if folder is not None:
            return [Level("product", name, str(folder), f"products/{name}")]
    folder = str(books.book_home(start) / "products")
    names = sorted(n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n))) if os.path.isdir(folder) else []
    return [Level("product", n, os.path.join(folder, n), f"products/{n}") for n in names]


def levels(root: str, start: str | None = None) -> list[Level]:
    artifacts = str(core_config.resolve_artifacts_dir())
    origin = Path(start if start is not None else os.getcwd())
    found = [Level("company", "", os.path.join(artifacts, "company"), "company")]
    for team in teams_of(root, origin, artifacts):
        found.append(Level("team", team, os.path.join(artifacts, "teams", team), f"teams/{team}"))
    return found + product_levels(origin)


def teams_of(root: str, origin: Path, artifacts: str) -> list[str]:
    """The team the code at `origin` names, or every team when `origin` is the artifacts folder."""
    if books.namespaced(origin):
        folder = os.path.join(artifacts, "teams")
        return sorted(n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n))) if os.path.isdir(folder) else []
    team = books.book_settings(origin).team or team_of(root)
    return [team] if team else []


def parse(path: str, level: Level) -> Page:
    fields, header, body, offset = decisions.read_page(path, ("sources", "status", "pins"))
    pins = tuple(pin.strip() for pin in fields.get("pins", "").split(",") if pin.strip())
    return Page(os.path.relpath(path, level.folder).removesuffix(".md").replace(os.sep, "/"), level, fields.get("date", ""), fields.get("status", ""), body, offset, header, pins)


def load(level: Level) -> list[Page]:
    if not os.path.isdir(level.folder):
        return []
    flat = [os.path.join(level.folder, name) for name in sorted(os.listdir(level.folder)) if name.endswith(".md")]
    return [parse(path, level) for path in [*flat, *classified(level.folder)]]


def classified(folder: str) -> list[str]:
    """The pages a book sorts by feature: every markdown file under its `features/` folder, at any depth."""
    return sorted(os.path.join(place, name) for place, _, names in os.walk(os.path.join(folder, FEATURES)) for name in names if name.endswith(".md"))


def problems(page: Page) -> list[str]:
    found = [] if page.date else ["has no date: line"]
    return found + ([] if page.statement() else ["has an empty body"])


def cmd_pages(args: Any, root: str | None = None) -> int:
    from ostler.book import views
    from ostler.book.index import book_root

    root = root if root is not None else book_root(os.getcwd())
    chosen = [level for level in levels(root) if args.level in (None, level.kind)]
    pages = [page for level in chosen for page in load(level)]
    if getattr(args, "stamp", None):
        return views.cmd_stamp(pages, args.stamp)
    if getattr(args, "stale", False):
        return views.cmd_stale(pages)
    if args.check:
        broken = [(page, problems(page)) for page in pages]
        for page, found in broken:
            if found:
                print(f"{page.path} {' and '.join(found)}")
        return 1 if any(found for _, found in broken) else 0
    for page in pages:
        status = f"  {page.status}" if page.status else ""
        print(f"{page.level.kind}  {page.slug}  {page.date}{status}  {page.statement()}")
    return 0


def add_parser(sub: Any) -> None:
    parser = sub.add_parser("pages", help="list the pages of the company, team and product books, one line each: level, slug, date, status, statement")
    parser.add_argument("--level", choices=LEVELS, help="list this level only")
    asked = parser.add_mutually_exclusive_group()
    asked.add_argument("--check", action="store_true", help="name each page with no date: line or an empty body, and exit 1 if any")
    asked.add_argument("--stale", action="store_true",
                       help="list each view whose pinned elements no longer say what they said when it was stamped, and exit 1 if any")
    asked.add_argument("--stamp", metavar="SLUG", help="keep what each element this view pins says now, in SLUG.pins beside the page")
