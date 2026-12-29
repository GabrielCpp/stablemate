"""The pages of a milestone cut by product area, and the journeys of any milestone folder."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from ostler import markdown, registry
from ostler.model import read_doc

AREAS_DIR = "areas"
JOURNEYS_DIR = "journeys"
AREA_FILE = "area.md"
JOURNEY_LEVEL = 3
SERVICES_LABEL = "services"

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_URL_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Journey:
    """One user journey: its slug, its title, its prose, the books it goes through and where it is written."""

    slug: str
    title: str
    text: str
    services: tuple[str, ...]
    path: Path
    line: int


def journey_slug(title: str) -> str:
    """The file stem of a journey's mockup: its title lowercased, runs of non-alphanumerics as `-`."""
    return _NON_ALNUM.sub("-", title.strip().lower()).strip("-")


def is_by_area(folder: Path) -> bool:
    """Whether the milestone in *folder* is cut by area: it has an `areas/` folder or an `## Areas` section."""
    if (folder / AREAS_DIR).is_dir():
        return True
    page = folder / registry.MILESTONE_FILE
    return page.is_file() and read_doc(page).find_section(registry.MILESTONE_AREAS_HEADING) is not None


def area_folders(folder: Path) -> list[Path]:
    """Each area folder of the milestone in *folder*, by name."""
    base = folder / AREAS_DIR
    return sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []


def area_pages(folder: Path) -> list[Path]:
    """The `area.md` of each area that has one."""
    return [page for area in area_folders(folder) if (page := area / AREA_FILE).is_file()]


def journey_pages(area: Path) -> list[Path]:
    """The journey pages of one area folder, by name."""
    return sorted((area / JOURNEYS_DIR).glob("*.md"))


def contract_pages(folder: Path) -> list[Path]:
    """Every page the owner approves: `milestone.md`, then each area page followed by its journeys."""
    pages = [folder / registry.MILESTONE_FILE]
    for area in area_folders(folder):
        pages += [page for page in (area / AREA_FILE, *journey_pages(area)) if page.is_file()]
    return pages


def journeys(folder: Path) -> list[Journey]:
    """The journeys of the milestone in *folder*: `target/manuals/` use cases, one per journey page, or one per `###` of `## User Journeys`."""
    from ostler import milestone_target

    if milestone_target.has_target(folder):
        return milestone_target.target_journeys(folder)
    if is_by_area(folder):
        return [_paged(page) for area in area_folders(folder) for page in journey_pages(area)]
    page = folder / registry.MILESTONE_FILE
    return list(_headed(page)) if page.is_file() else []


def _paged(page: Path) -> Journey:
    doc = read_doc(page)
    services = (doc.frontmatter or {}).get(SERVICES_LABEL)
    title, at, prose = page.stem, 0, []
    for number, line in enumerate(doc.body.splitlines(), 1):
        if not at and line.startswith("# "):
            title, at = line[2:].strip(), number
        else:
            prose.append(line)
    return Journey(
        slug=page.stem, title=title, text=" ".join(" ".join(prose).split()),
        services=_names(",".join(map(str, services)) if isinstance(services, list) else str(services or "")),
        path=page, line=doc.body_offset + max(at, 1))


def _headed(page: Path) -> Iterator[Journey]:
    doc = read_doc(page)
    section = doc.find_section(registry.MILESTONE_JOURNEYS_HEADING)
    for child in section.children if section is not None else ():
        if child.level != JOURNEY_LEVEL:
            continue
        bullet = child.labelled(SERVICES_LABEL)
        prose = [line for line in child.body.splitlines()
                 if not line.strip().lower().lstrip("-*").strip().startswith(f"{SERVICES_LABEL}:")]
        title = child.title.strip()
        yield Journey(
            slug=journey_slug(title), title=title, text=" ".join(" ".join(prose).split()),
            services=_names(bullet.value if bullet is not None else ""),
            path=page, line=doc.body_offset + child.line_start + 1)


def links(page: Path) -> list[tuple[str, Path, int]]:
    """Each relative link of *page*: the address as written, the file it names and its line."""
    doc = read_doc(page)
    return [(href, target, doc.body_offset + line)
            for _text, href, line in markdown.iter_links(doc.body)
            if (target := _target(page.parent, href)) is not None]


def _target(folder: Path, href: str) -> Path | None:
    name = href.strip().split("#", 1)[0].split("?", 1)[0]
    return None if not name or _URL_SCHEME.match(href.strip()) else (folder / unquote(name)).resolve()


def _names(value: str) -> tuple[str, ...]:
    return tuple(b for b in (part.strip().strip("`").strip() for part in value.split(",")) if b)
