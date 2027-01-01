"""The places of the manuals and design pages each story delivers, and the places no story does."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from ostler import markdown
from ostler._vendor.stablemate_core import books, config as core_config
from ostler.finding import Finding
from ostler.model import Graph, Milestone, Story, document_anchors, read_doc
from ostler.select import is_done
from ostler.servicebook.loading import BookError
from ostler.servicebook.scenarios import UseCase, case_named, read_manual
from ostler.system_design import linked

_ENTRY = re.compile(r"^(?P<page>[^#\s]+?)(?:\.md)?#(?P<anchor>\S+?)(?:\s+steps?\s+(?P<first>\d+)(?:-(?P<last>\d+))?)?$")
_PROMISES = ("feature", "lifecycle")
_CONTRACT = "contract"
FORM = "`<page>#<use case> steps <first>-<last>` or `<page>#<section>`, as `ostler search` prints the place"


class NoSuchPlace(ValueError):
    """An entry of a `delivers:` list that leads nowhere."""


@dataclass(frozen=True)
class Place:
    page: str
    anchor: str
    steps: tuple[int, ...] = ()

    def __str__(self) -> str:
        named = f"{self.page.removesuffix('.md')}#{self.anchor}"
        if not self.steps:
            return named
        first, last = self.steps[0], self.steps[-1]
        return f"{named} step {first}" if first == last else f"{named} steps {first}-{last}"


@dataclass(frozen=True)
class Delivery:
    story: Story
    epic: str
    place: Place

    @property
    def open(self) -> bool:
        return not is_done(self.story.status)

    @property
    def by(self) -> str:
        return f"story {self.story.eid or self.story.slug} ({self.story.title})"


def _numbered(case: UseCase) -> tuple[int, ...]:
    return tuple(range(1, 1 + sum(not step.startswith("Result:") for step in case.steps)))


def is_manual(page: str) -> bool:
    return "/manuals/" in page


class Pages:
    """The manuals and design pages under one book root, each read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._cases: dict[str, dict[str, tuple[int, ...]]] = {}
        self._sections: dict[str, dict[str, tuple[str, ...]]] = {}

    def cases(self, page: str) -> dict[str, tuple[int, ...]]:
        """The steps of each use case of a manual, by the number of the use case."""
        if page not in self._cases:
            try:
                found = {case.code: _numbered(case) for case in read_manual(self.root / page, page)} if is_manual(page) else {}
            except BookError as error:
                raise NoSuchPlace(str(error)) from error
            self._cases[page] = found
        return self._cases[page]

    def sections(self, page: str) -> dict[str, tuple[str, ...]]:
        """The anchors of the sections above each section of a page, by the section's own anchor."""
        if page not in self._sections:
            doc = read_doc(self.root / page)
            anchors = document_anchors(doc)
            found: dict[str, tuple[str, ...]] = {}

            def walk(sections: list[markdown.Section], above: tuple[str, ...]) -> None:
                for section in sections:
                    anchor = anchors.get(section.line_start, "") if section.level else ""
                    if anchor and not case_named(f"## {section.title.strip()}"):
                        found[anchor] = above
                    walk(section.children, (*above, anchor) if anchor else above)

            walk(doc.sections, ())
            self._sections[page] = found
        return self._sections[page]

    def place(self, entry: str) -> Place:
        read = _ENTRY.match(entry.strip())
        if read is None:
            raise NoSuchPlace(f"`{entry}` is not written as {FORM}")
        page, anchor = f"{read['page']}.md", read["anchor"]
        if not (self.root / page).is_file():
            raise NoSuchPlace(f"`{entry}` names no page")
        cases = self.cases(page)
        if anchor in cases:
            return Place(page, anchor, self._steps(entry, read, cases[anchor]))
        if anchor not in self.sections(page):
            raise NoSuchPlace(f"`{entry}` names no use case or section of its page")
        if read["first"]:
            raise NoSuchPlace(f"`{entry}` names steps, and only a use case has steps")
        return Place(page, anchor)

    @staticmethod
    def _steps(entry: str, read: re.Match[str], every: tuple[int, ...]) -> tuple[int, ...]:
        if not read["first"]:
            return every
        first, last = int(read["first"]), int(read["last"] or read["first"])
        asked = tuple(range(first, last + 1))
        if not asked or not set(asked) <= set(every):
            raise NoSuchPlace(f"`{entry}` names a step its use case lacks, which has steps 1-{len(every)}")
        return asked

    def promises(self, page: str) -> list[Place]:
        """Every place of a page that says what the product does: each use case, or the feature, the lifecycle and each contract item."""
        if is_manual(page):
            return [Place(page, code, steps) for code, steps in self.cases(page).items()]
        return [
            Place(page, anchor) for anchor, above in self.sections(page).items()
            if anchor in _PROMISES or (above and above[-1] == _CONTRACT)
        ]

    def holds(self, place: Place, other: Place) -> bool:
        """Whether *place* is *other* or a section above it."""
        return place.page == other.page and (
            place.anchor == other.anchor or place.anchor in self.sections(other.page).get(other.anchor, ()))


def entries(frontmatter: Mapping) -> list[str]:
    value = frontmatter.get("delivers")
    parts = value if isinstance(value, list) else []
    return list(dict.fromkeys(str(part).strip() for part in parts if str(part).strip()))


def book_root(graph: Graph) -> Path:
    return books.book_home(graph.code or graph.root)


def _target_folders_for(code: Path) -> list[Path]:
    from ostler import milestone_target

    mroot = books.milestones_home(code)
    if mroot is None or not mroot.is_dir():
        return []
    return [
        d for d in sorted(mroot.iterdir())
        if d.is_dir() and milestone_target.has_target(d)
        and (not (d / "milestone.md").is_file() or str((read_doc(d / "milestone.md").frontmatter or {}).get("status") or "") != "superseded")
    ]


def _validate_target(entry: str, folders: list[Path]) -> str | None:
    from ostler import milestone_target

    if not folders:
        return f"`delivers:` entry `{entry}` names a target unit, and no milestone has a `target/` folder"
    errs = [milestone_target.validate_target_entry(folder, entry) for folder in folders]
    return None if any(err is None for err in errs) else f"`delivers:` entry {errs[0]}"


def faults(frontmatter: Mapping, code: Path) -> list[str]:
    """What is wrong with a story's `delivers:` list: it is missing, or an entry leads nowhere. Code with no design page or target milestone owes no list."""
    target_folders = _target_folders_for(code)
    if not books.systems_home(code).is_dir() and not target_folders:
        return []
    if not isinstance(frontmatter.get("delivers"), list):
        return ["the front matter has no `delivers:` list: name each place of a manual or a design page the story makes true, "
                f"as {FORM}, or write `delivers: []` when it changes none"]
    pages, found = Pages(books.book_home(code)), []
    for entry in entries(frontmatter):
        if entry.startswith("target/"):
            if err := _validate_target(entry, target_folders):
                found.append(err)
            continue
        try:
            pages.place(entry)
        except NoSuchPlace as error:
            found.append(f"`delivers:` entry {error}")
    return found


def deliveries(graph: Graph, pages: Pages) -> Iterator[Delivery]:
    """Each place each story delivers. An entry that leads nowhere is left to `check`."""
    for epic, story, entry in _written(graph):
        if entry.startswith("target/"):
            continue
        try:
            yield Delivery(story, epic, pages.place(entry))
        except NoSuchPlace:
            continue


def _written(graph: Graph) -> Iterator[tuple[str, Story, str]]:
    for epic in graph.epics:
        for story in epic.stories:
            if story.story_md is not None:
                for entry in entries(read_doc(story.story_md).frontmatter or {}):
                    yield epic.name, story, entry


def _check_target_delivery(
    entry: str,
    folders: list[Path],
    units_cache: dict[Path, object],
    target_owners: dict[tuple[Path, str, str, int], Story],
    epic: str,
    story: Story,
    findings: list[Finding],
) -> None:
    from ostler import milestone_target

    matched_folder: Path | None = None
    matched_steps: set[str] = set()
    first_err = ""
    for folder in folders:
        try:
            units = units_cache.get(folder)
            if units is None:
                units = milestone_target.extract_target_units(folder)
                units_cache[folder] = units
        except BookError as exc:
            first_err = first_err or str(exc)
            continue
        assert isinstance(units, milestone_target.TargetUnits)
        ms, _, _, _, _, errs = milestone_target.expand_target_entry(entry, units)
        if not errs:
            matched_folder, matched_steps = folder, ms
            break
        first_err = first_err or errs[0]
    if matched_folder is None:
        err_msg = (
            f"`delivers:` entry {first_err}"
            if first_err
            else f"`delivers:` entry `{entry}` names a target unit, and the story's milestone has no `target/` folder"
        )
        findings.append(Finding(
            "error", "unknown-delivery", f"story '{story.slug}' delivers a place that is not there: {err_msg}",
            epic, story.slug, path=story.path, line=1, suggestion="name an existing unit under `target/`"))
        return
    for key in sorted(matched_steps):
        page_uc, num_s = key.rsplit(" step ", 1)
        page, code = page_uc.split("#", 1)
        step_num = int(num_s)
        other = target_owners.setdefault((matched_folder, page, code, step_num), story)
        if other is not story:
            findings.append(Finding(
                "error", "step-delivered-twice",
                f"stories '{other.slug}' and '{story.slug}' both deliver {Place(page, code, (step_num,))}",
                epic, story.slug, path=story.path, line=1, suggestion="leave the step to one story"))
            return


def check(graph: Graph, findings: list[Finding]) -> None:
    """Refuse an open story's entry that leads nowhere, and a use case step two open stories deliver."""
    from ostler import milestone_target

    pages = Pages(book_root(graph))
    active_target = [m.path.parent for m in graph.milestones if m.status != "superseded" and milestone_target.has_target(m.path.parent)]
    epic_milestones: dict[str, list[Milestone]] = {}
    for m in graph.milestones:
        for ref in m.epics:
            resolved = graph.epic_by_ref(ref)
            epic_milestones.setdefault(resolved.name if resolved is not None else ref, []).append(m)
    units_cache: dict[Path, object] = {}
    owners: dict[tuple[str, str, int], Story] = {}
    target_owners: dict[tuple[Path, str, str, int], Story] = {}
    for epic, story, entry in _written(graph):
        if is_done(story.status):
            continue
        if entry.startswith("target/"):
            folders = (
                [m.path.parent for m in epic_milestones[epic] if m.status != "superseded" and milestone_target.has_target(m.path.parent)]
                if epic in epic_milestones else active_target
            )
            _check_target_delivery(entry, folders, units_cache, target_owners, epic, story, findings)
            continue
        try:
            place = pages.place(entry)
        except NoSuchPlace as error:
            findings.append(Finding(
                "error", "unknown-delivery", f"story '{story.slug}' delivers a place that is not there: {error}",
                epic, story.slug, path=story.path, line=1, suggestion="name the place as `ostler search` prints it"))
            continue
        taken = {step: other for step in place.steps if (other := owners.setdefault((place.page, place.anchor, step), story)) is not story}
        if taken:
            step, other = next(iter(taken.items()))
            findings.append(Finding(
                "error", "step-delivered-twice",
                f"stories '{other.slug}' and '{story.slug}' both deliver {Place(place.page, place.anchor, (step,))}",
                epic, story.slug, path=story.path, line=1, suggestion="leave the step to one story"))


def beside(graph: Graph, story: str) -> list[str]:
    """What other open stories deliver on the pages the story of the id *story* delivers to, each place with its story."""
    told = [each for each in deliveries(graph, Pages(book_root(graph))) if each.open or each.story.eid == story]
    pages = {each.place.page for each in told if each.story.eid == story}
    return [f"{each.place}: {each.by}" for each in told if each.story.eid != story and each.place.page in pages]


def _named(page: Path, roots: tuple[Path, ...]) -> str:
    return next((page.relative_to(root.resolve()).as_posix() for root in roots if page.is_relative_to(root.resolve())), "")


def promised(graph: Graph, milestone: Milestone, pages: Pages) -> list[Place]:
    """Every place the pages a milestone links promise."""
    roots = (pages.root, core_config.resolve_artifacts_dir())
    named = (_named(page, roots) for page in linked.pages(milestone.path))
    return [place for page in named if page and (pages.root / page).is_file() for place in pages.promises(page)]


def _milestone_epic_names(graph: Graph, milestone: Milestone) -> set[str]:
    names: set[str] = set()
    for ref in milestone.epics:
        resolved = graph.epic_by_ref(ref)
        names.add(resolved.name if resolved is not None else ref)
    return names


def _target_gaps(graph: Graph, milestone: Milestone) -> list[Place]:
    from ostler import milestone_target

    folder = milestone.path.parent
    if not milestone_target.has_target(folder):
        return []
    try:
        units = milestone_target.extract_target_units(folder)
    except BookError:
        return []
    epic_names = _milestone_epic_names(graph, milestone)
    cov = [set[str]() for _ in range(5)]
    for epic_name, _story, entry in _written(graph):
        if epic_name in epic_names and entry.startswith("target/"):
            for acc, got in zip(cov, milestone_target.expand_target_entry(entry, units)[:5], strict=True):
                acc |= got
    cov_ms, cov_mr, cov_fs, cov_mk, cov_ss = cov
    by_case: dict[tuple[str, str], list[int]] = {}
    for key in sorted(units.manual_steps - cov_ms):
        page_uc, num_s = key.rsplit(" step ", 1)
        page, code = page_uc.split("#", 1)
        by_case.setdefault((page, code), []).append(int(num_s))
    found = [Place(page, code, run) for (page, code), nums in sorted(by_case.items()) for run in _runs(tuple(sorted(nums)))]
    for group in (units.manual_removals - cov_mr, units.feature_sections - cov_fs, units.system_sections - cov_ss, units.mockup_units - cov_mk):
        for item in sorted(group):
            page, anchor = item.split("#", 1)
            found.append(Place(page, anchor))
    return found


def planned(graph: Graph, milestone: Milestone) -> list[Delivery]:
    """Each place an open story of the milestone's epics delivers."""
    epic_names = _milestone_epic_names(graph, milestone)
    return [each for each in deliveries(graph, Pages(book_root(graph))) if each.open and each.epic in epic_names]


def gaps(graph: Graph, milestone: Milestone) -> list[Place]:
    """Each place of the milestone's linked pages (and `target/` units) that no story delivers, open or done."""
    pages = Pages(book_root(graph))
    told = list(deliveries(graph, pages))
    found: list[Place] = []
    for place in promised(graph, milestone, pages):
        same = [each.place for each in told if pages.holds(each.place, place)]
        if not place.steps:
            found += [] if same else [place]
            continue
        given = {step for each in same for step in each.steps}
        left = tuple(step for step in place.steps if step not in given)
        found += [Place(place.page, place.anchor, run) for run in _runs(left)]
    found.extend(_target_gaps(graph, milestone))
    return found


def _runs(steps: tuple[int, ...]) -> list[tuple[int, ...]]:
    runs: list[tuple[int, ...]] = []
    for step in steps:
        if runs and runs[-1][-1] == step - 1:
            runs[-1] = (*runs[-1], step)
        else:
            runs.append((step,))
    return runs
