"""A milestone folder: which one a run works on, and whether it is ready to be approved."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ostler import markdown, milestone_areas, milestone_target, registry
from ostler._vendor.stablemate_core import books
from ostler.finding import Finding
from ostler.model import Graph, Milestone, read_doc, required_section_problems

BLOCKING_STATUSES = frozenset({"approved", "authored", "delivered"})
SKIPPED_STATUSES = frozenset({"superseded"})

BOOKS_DIR = "services"
BOOK_FILE = "service.py"


class MilestoneSelectionError(ValueError):
    """The milestone asked for does not have the status a run needs, or none or several do and no name was given."""


def service_books(graph: Graph, code: Path | None = None) -> set[str]:
    """The names of the service books: each folder under `services/` that holds a `service.py`, only those of the repositories *code* knows when it is a checkout outside the artifacts folder."""
    return set(_book_homes(graph, code))


def select_milestone(graph: Graph, status: str, name: str = "") -> Milestone:
    """The milestone *name* when it has *status*, or the only one with that status when no name is given."""
    known = ", ".join(f"{m.name} ({m.status or 'no status'})" for m in graph.milestones) or "none"
    if name:
        named = graph.milestone_by_name(name)
        if named is None:
            raise MilestoneSelectionError(f"no milestone '{name}', the milestones are: {known}")
        if named.status != status:
            raise MilestoneSelectionError(
                f"milestone {named.name} is {named.status or 'without a status'}, and it must be `{status}`")
        return named
    found = [m for m in graph.milestones if m.status == status]
    if len(found) == 1:
        return found[0]
    if not found:
        raise MilestoneSelectionError(f"no milestone is {status}, the milestones are: {known}")
    names = ", ".join(m.name for m in found)
    raise MilestoneSelectionError(f"{len(found)} milestones are {status}, name one of: {names}")


def check_layout(graph: Graph, f: list[Finding]) -> None:
    """Flat milestone files, an error whatever the status, and folders without a number."""
    mroot = graph.doc_roots.get("milestones")
    if mroot is None or not mroot.is_dir():
        return
    for path in sorted(mroot.glob("*.md")):
        if not path.is_file() or path.name in registry.RESERVED_FILES:
            continue
        try:
            fm = dict(read_doc(path).frontmatter or {})
        except OSError:
            continue
        if registry.base_type(registry.type_of(fm)) != "milestone":
            continue
        rel = _rel(graph, path)
        slug = path.stem
        f.append(Finding(
            "error", "legacy-milestone-file",
            f"{rel}: a milestone is a folder, move it to `{mroot}/{slug}/milestone.md`",
            path=rel, line=1, ref=slug,
            suggestion=f"mkdir -p {mroot}/{slug} && mv {path} {mroot}/{slug}/milestone.md"))
    unnumbered = [m for m in graph.milestones if registry.epic_seq(m.path.parent.name) is None]
    first = registry.next_epic_seq(m.path.parent.name for m in graph.milestones)
    for position, milestone in enumerate(unnumbered):
        rel = _rel(graph, milestone.path.parent)
        numbered = registry.epic_dir_name(first + position, milestone.path.parent.name)
        f.append(Finding(
            "warn", "milestone-folder-unnumbered",
            f"{rel}: a milestone folder carries its order as a number, as an epic's does",
            path=_rel(graph, milestone.path), line=1, ref=milestone.name,
            suggestion=f"git mv {rel} {_rel(graph, milestone.path.parent.parent)}/{numbered}"))


def check_milestone(graph: Graph, milestone: Milestone) -> list[Finding]:
    """The readiness findings of one milestone, error or warn by its status, none once superseded."""
    from ostler import milestone_docs, milestone_registry

    if milestone.status in SKIPPED_STATUSES:
        return []
    if not milestone.path.is_file():
        return []
    folder = milestone.path.parent
    by_target = milestone_target.has_target(folder)
    by_registry = not by_target and bool(milestone_registry.registered_materials(milestone))
    by_area = not by_target and not by_registry and milestone_areas.is_by_area(folder)
    if milestone.kind == registry.MILESTONE_TECHNICAL:
        sections = registry.TECHNICAL_MILESTONE_SECTIONS
    elif by_target or by_registry:
        sections = registry.MILESTONE_TARGET_SECTIONS
    else:
        sections = registry.MILESTONE_BY_AREA_SECTIONS if by_area else registry.MILESTONE_SECTIONS
    found = _missing_sections(graph, milestone, milestone.path, sections)
    if by_target:
        found += milestone_target.validate_target_milestone(graph, milestone, service_books(graph))
    elif by_registry:
        found += milestone_docs.doctor_findings(graph, milestone)
    elif by_area:
        found += _area_findings(graph, milestone)
    for page in milestone_areas.contract_pages(folder):
        found += _open_decisions(graph, milestone, page)
        found += _dangling_links(graph, page)
    if not by_target and not by_registry:
        found += _journey_findings(graph, folder)
    if milestone.status in BLOCKING_STATUSES:
        return found
    return [replace(fd, severity="warn") for fd in found]


def check_milestones(graph: Graph, f: list[Finding]) -> None:
    """Layout, the milestones this checkout does not read, then the readiness check of every milestone."""
    from ostler import product_gc

    check_layout(graph, f)
    check_unread(graph, f)
    for milestone in graph.milestones:
        f.extend(check_milestone(graph, milestone))
        f.extend(check_epic_list(graph, milestone))
    f.extend(product_gc.doctor_findings(graph))


def check_unread(graph: Graph, f: list[Finding]) -> None:
    """The milestones of other products, when the product read from here holds none: an error for each approved one."""
    mroot = graph.doc_roots.get("milestones")
    if mroot is None or mroot.is_dir():
        return
    for path in sorted(mroot.parent.parent.glob(f"*/{mroot.name}/*/{registry.MILESTONE_FILE}")):
        try:
            fm = dict(read_doc(path).frontmatter or {})
        except OSError:
            continue
        if registry.base_type(registry.type_of(fm)) != "milestone":
            continue
        rel = _rel(graph, path)
        product = path.parent.parent.parent.name
        f.append(Finding(
            "error" if str(fm.get("status") or "") in BLOCKING_STATUSES else "warn", "milestone-not-read",
            f"{rel}: this milestone of product `{product}` is not read from here, where the product is "
            f"`{mroot.parent.name}`, so nothing checked it and Author will not find it. Run from the "
            f"code checkout whose manifest sets `book.product: {product}`",
            path=rel, line=1, ref=path.parent.name))


def check_epic_list(graph: Graph, milestone: Milestone) -> list[Finding]:
    """The epic list Author writes: by id, and shown in `## Epics`; error or warn by status, none once superseded."""
    if milestone.status in SKIPPED_STATUSES:
        return []
    try:
        doc = read_doc(milestone.path)
    except OSError:
        return []
    found = _epic_list_findings(graph, milestone, doc, _rel(graph, milestone.path))
    if milestone.status in BLOCKING_STATUSES:
        return found
    return [replace(fd, severity="warn") for fd in found]


def _missing_sections(graph: Graph, milestone: Milestone, page: Path,
                      specs: tuple[registry.SectionSpec, ...]) -> list[Finding]:
    found: list[Finding] = []
    rel = _rel(graph, page)
    for spec, problem in required_section_problems(read_doc(page), specs):
        state = "absent" if problem == "missing" else "empty, it needs prose"
        found.append(Finding(
            "error", "milestone-missing-section",
            f"{rel}: the required `## {spec.heading}` section is {state}",
            path=rel, line=1, ref=milestone.name, suggestion=f"## {spec.heading}"))
    return found


def epics_section_lines(graph: Graph, milestone: Milestone) -> list[str]:
    """The body ostler writes under a milestone's `## Epics`: one numbered line per epic, in coding order."""
    lines: list[str] = []
    for position, ref in enumerate(milestone.epic_refs, 1):
        epic = graph.epic_by_ref(ref)
        if epic is None:
            lines.append(f"{position}. `{ref}`, which names no epic")
        else:
            lines.append(f"{position}. {epic.title or epic.slug} (`{epic.eid or epic.name}`)")
    return lines


def _epic_list_findings(graph: Graph, milestone: Milestone, doc: markdown.MarkdownDoc,
                        rel: str) -> list[Finding]:
    """An epic listed by name instead of its id, and a `## Epics` section that is not the list."""
    if graph.profile != "full":
        return []
    found: list[Finding] = []
    fix = f"ostler milestone epics {milestone.name}"
    for ref in milestone.epic_refs:
        epic = graph.epic_by_ref(ref)
        if epic is not None and epic.eid and ref != epic.eid:
            found.append(Finding(
                "error", "milestone-epic-by-name",
                f"{rel}: `epics:` lists '{ref}' by name, list the epic by its id {epic.eid}",
                path=rel, line=1, ref=ref, suggestion=fix))
    section = doc.find_section(registry.MILESTONE_EPICS_HEADING)
    stated = [] if section is None else [
        line.strip() for line in section.body.splitlines() if line.strip()]
    expected = epics_section_lines(graph, milestone)
    if stated != expected:
        state = "absent" if section is None else "not the `epics:` list"
        found.append(Finding(
            "error", "milestone-epics-section",
            f"{rel}: the `## {registry.MILESTONE_EPICS_HEADING}` section is {state}, "
            f"so a reader cannot see which epics deliver the milestone",
            path=rel, line=1 if section is None else doc.body_offset + section.line_start + 1,
            ref=milestone.name, suggestion=fix))
    return found


def _area_findings(graph: Graph, milestone: Milestone) -> list[Finding]:
    """The faults of the areas: none at all, one with no page or no journey, and a page its parent does not link."""
    folder = milestone.path.parent
    rel = _rel(graph, milestone.path)
    areas = milestone_areas.area_folders(folder)
    if not areas:
        return [Finding(
            "error", "milestone-area-page", f"{rel}: the milestone has no area, write one at "
            f"`{milestone_areas.AREAS_DIR}/<area>/{milestone_areas.AREA_FILE}`", path=rel, line=1, ref=milestone.name)]
    found: list[Finding] = []
    for area in areas:
        page = area / milestone_areas.AREA_FILE
        if not page.is_file():
            found.append(Finding(
                "error", "milestone-area-page",
                f"{_rel(graph, area)}: the area has no `{milestone_areas.AREA_FILE}`", path=rel, line=1, ref=area.name))
            continue
        found += _unlinked(graph, milestone.path, page)
        found += _missing_sections(graph, milestone, page, registry.AREA_SECTIONS)
        pages = milestone_areas.journey_pages(area)
        if not pages:
            found.append(Finding(
                "error", "milestone-area-page",
                f"{_rel(graph, page)}: the area has no journey, write one at "
                f"`{milestone_areas.JOURNEYS_DIR}/<journey-slug>.md`", path=_rel(graph, page), line=1, ref=area.name))
        for journey in pages:
            found += _unlinked(graph, page, journey)
    return found


def _unlinked(graph: Graph, parent: Path, child: Path) -> list[Finding]:
    if any(target == child.resolve() for _href, target, _line in milestone_areas.links(parent)):
        return []
    rel = _rel(graph, parent)
    return [Finding(
        "error", "milestone-page-unlinked",
        f"{rel}: it does not link `{child.relative_to(parent.parent).as_posix()}`, so the owner would approve "
        f"this page without meeting that one", path=rel, line=1, ref=child.stem)]


def _open_decisions(graph: Graph, milestone: Milestone, page: Path) -> list[Finding]:
    doc = read_doc(page)
    section = doc.find_section(registry.MILESTONE_OPEN_DECISIONS_HEADING)
    if section is None:
        return []
    rel = _rel(graph, page)
    return [Finding(
        "error", "milestone-open-decisions",
        f"{rel}: `## {registry.MILESTONE_OPEN_DECISIONS_HEADING}` exists, so a decision is still "
        f"open, settle it in the right section and delete this one",
        path=rel, line=doc.body_offset + section.line_start + 1, ref=milestone.name)]


def _dangling_links(graph: Graph, page: Path) -> list[Finding]:
    rel = _rel(graph, page)
    return [
        Finding("error", "milestone-dangling-link", f"{rel}: the link `{href}` resolves to no file",
                path=rel, line=line, ref=href)
        for href, target, line in milestone_areas.links(page) if not target.exists()]


def _journey_findings(graph: Graph, folder: Path) -> list[Finding]:
    found: list[Finding] = []
    known_books = service_books(graph)
    fix = "services: [<book>, <book>]" if milestone_areas.is_by_area(folder) else "- services: <book>, <book>"
    for journey in milestone_areas.journeys(folder):
        rel = _rel(graph, journey.path)
        if not journey.services:
            found.append(Finding(
                "error", "milestone-journey-services",
                f"{rel}: the journey `{journey.title}` has no `{fix}` line",
                path=rel, line=journey.line, ref=journey.slug, suggestion=fix))
        found.extend(Finding(
            "error", "milestone-journey-services",
            f"{rel}: the journey `{journey.title}` names the book `{book}`, which does not exist "
            f"under {BOOKS_DIR}/",
            path=rel, line=journey.line, ref=journey.slug)
            for book in journey.services if book not in known_books)
    return found


def _book_homes(graph: Graph, code: Path | None = None) -> dict[str, list[Path]]:
    """Each service book by name, with every folder that holds one of its `service.py` files: under `services/`, or under each repository folder of the artifacts folder, only those *code* knows when it is a checkout outside the artifacts folder."""
    home = Path(books.book_home(graph.root))
    base = home / BOOKS_DIR
    if not base.is_dir():
        return {}
    found: dict[str, list[Path]] = {}
    if books.namespaced(home):
        known = None if code is None or books.namespaced(code) else set(books.book_checkouts(code))
        for repository in sorted(d for d in base.iterdir() if d.is_dir() and not (d / BOOK_FILE).is_file()
                                 and (known is None or d.name in known)):
            for name, homes in _homes_under(repository).items():
                found.setdefault(name, []).extend(homes)
        return found
    return _homes_under(base)


def _homes_under(base: Path) -> dict[str, list[Path]]:
    found: dict[str, list[Path]] = {}
    for folder in sorted(d for d in base.iterdir() if d.is_dir()):
        homes = [folder] if (folder / BOOK_FILE).is_file() else sorted(f.parent for f in folder.glob(f"*/{BOOK_FILE}"))
        if homes:
            found[folder.name] = homes
    return found


def _rel(graph: Graph, path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(graph.root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()
