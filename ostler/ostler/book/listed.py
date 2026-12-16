"""The services a repository says it has, `book.services` in its `agents.yml`, against the books it holds."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler._vendor.stablemate_core import books

if TYPE_CHECKING:
    from ostler.book.check import Finding
    from ostler.book.service import Service


def unwritten(start: Path) -> list[str]:
    """The listed services that hold no book yet."""
    home = books.book_home(start) / books.package_folder(books.service_package(start))
    return [name for name in books.book_settings(start).services
            if not (home / name / "service.py").is_file() and not any(home.glob(f"{name}/*/service.py"))]


def unwritten_findings(start: Path, told: bool) -> list[Finding]:
    from ostler.book.check import Finding

    return [Finding("services", f"agents.yml lists the service {name!r} and it has no book: write one under {books.service_folder(start, name)}/",
                    blocks=not told, told=told) for name in unwritten(start)]


def listing_findings(service: Service[Any], module: str, start: Path) -> list[Finding]:
    """What the repository's list of services says against this book. A listed service with no book is a note here, so
    the books of a repository can be written one at a time. `system --check` refuses it."""
    from ostler.book.check import Finding

    listed = books.book_settings(start).services
    package = books.service_package(start) + "."
    if not listed or service.documentation is not None or not module.startswith(package):
        return []
    name = module.removeprefix(package).split(".")[0]
    own = [] if name in listed else [
        Finding("services", f"{name!r} is no service agents.yml lists ({', '.join(listed)}): add it to `book.services`, or move what the book says into the book of the service it belongs to")]
    return [*own, *unwritten_findings(start, told=True)]
