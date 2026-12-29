"""The milestone a run authors, and the request it holds."""
from __future__ import annotations

import logging
import re
from collections import Counter
from pathlib import Path

from ostler import deliveries, markdown, milestone_areas, milestone_split, milestone_target, registry
from ostler.api import Ostler
from ostler.milestones import MilestoneSelectionError
from ostler.model import Graph, Milestone as ModelMilestone, read_doc
from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.request.value import Decision, Milestone, Request, RequestLine
from workhorse_workflows.kit.paths import ostler_for

_LINE = re.compile(r"^(R\d+)\.\s*(\S.*)$")
_TECHNICAL = (
    "This milestone is technical. It changes how the product is built and nothing a person sees. It gives one epic. "
    "A story names one cause and what is gone from the code once it is removed. Its acceptance is that every existing case still passes "
    "and that the cause is gone. A story that changes what a person sees is a defect."
)
_DECISION = re.compile(r"^\**\s*(?P<id>D\d+)\b\s*(?:\((?P<lines>[^)]*)\))?\s*\**[.:]?\**\s*(?P<text>.*)$")
_AMEND_STATUSES = frozenset({"approved", "authored"})
_MISSING_SPLIT_UNIT = re.compile(
    r"^missing (?:manual step|manual removal|feature section|system section|mockup unit): `([^`]+)`$"
)


def pick_milestone(okf: Ostler, milestone: str = "", *, amend: bool = False) -> ModelMilestone:
    """Resolve the milestone to author: approved normally, or approved/authored under amend."""
    if not amend:
        return okf.select_milestone("approved", milestone)
    milestones = okf.graph.milestones
    known = ", ".join(f"{m.name} ({m.status or 'no status'})" for m in milestones) or "none"
    if milestone:
        named = okf.graph.milestone_by_name(milestone)
        if named is None:
            raise MilestoneSelectionError(f"no milestone '{milestone}', the milestones are: {known}")
        if named.status not in _AMEND_STATUSES:
            raise MilestoneSelectionError(
                f"milestone {named.name} is {named.status or 'without a status'}, and it must be `approved` or `authored`"
            )
        return named
    found = [m for m in milestones if m.status in _AMEND_STATUSES]
    if len(found) == 1:
        return found[0]
    if not found:
        raise MilestoneSelectionError(f"no milestone is approved or authored, the milestones are: {known}")
    names = ", ".join(m.name for m in found)
    raise MilestoneSelectionError(f"{len(found)} milestones are approved or authored, name one of: {names}")


def undelivered_places(graph: Graph, found: ModelMilestone) -> list[str]:
    """Every undelivered place from linked pages and, for target milestones, missing target units."""
    raw_gaps = deliveries.gaps(graph, found)
    places = [str(place) for place in raw_gaps]
    covered: set[str] = set()
    for place in raw_gaps:
        if place.steps:
            base = f"{place.page.removesuffix('.md')}#{place.anchor}"
            for step in place.steps:
                covered.add(f"{base} step {step}")
        else:
            covered.add(str(place))
    if milestone_target.has_target(found.path.parent):
        report = milestone_split.check_split(graph, found.name)
        for error in report.errors:
            if hit := _MISSING_SPLIT_UNIT.match(error):
                unit = hit.group(1)
                if unit not in covered:
                    covered.add(unit)
                    places.append(unit)
    return places


def _checked_milestone(okf: Ostler, milestone: str, *, amend: bool) -> ModelMilestone:
    try:
        found = pick_milestone(okf, milestone, amend=amend)
    except MilestoneSelectionError as exc:
        raise ConfigError(f"author found no milestone to write: {exc}") from exc
    errors = [f for f in okf.milestone_readiness(found.name) if f.severity == "error"]
    if errors:
        listed = "\n".join(f"- [{f.code}] {f.message}" for f in errors)
        raise ConfigError(f"ostler reports errors on milestone '{found.name}':\n{listed}")
    return found


@blueprint.node
def select_milestone(logger: logging.Logger, milestone: str = "", repo_dir: str = "", amend: bool = False) -> Milestone:
    """Find the milestone to author, checking readiness and (under amend) target layout and undelivered units."""
    okf = ostler_for(repo_dir)
    found = _checked_milestone(okf, milestone, amend=amend)
    if amend:
        if not milestone_target.has_target(found.path.parent):
            raise ConfigError(f"cannot amend milestone '{found.name}': it has no `target/` folder")
        if not undelivered_places(okf.graph, found):
            raise ConfigError(f"cannot amend milestone '{found.name}': it has no undelivered units")
    logger.info("authoring milestone %s", found.name)
    return Milestone(name=found.name, folder=found.path.parent.resolve().as_posix())


@blueprint.node
def load_milestone(logger: logging.Logger, milestone: str = "", repo_dir: str = "", amend: bool = False) -> Milestone:
    """Resolve a milestone for a subflow without requiring remaining undelivered units."""
    okf = ostler_for(repo_dir)
    found = _checked_milestone(okf, milestone, amend=amend)
    if amend and not milestone_target.has_target(found.path.parent):
        raise ConfigError(f"cannot amend milestone '{found.name}': it has no `target/` folder")
    return Milestone(name=found.name, folder=found.path.parent.resolve().as_posix())


def _outcome_lines(doc: markdown.MarkdownDoc) -> list[RequestLine]:
    section = doc.find_section("Outcome")
    if section is None:
        return []
    written = [" ".join(bullet.text.split()) for bullet in section.bullets]
    written += [raw.strip()[1:].strip() for raw in section.body.splitlines() if raw.strip().startswith(">")]
    found: list[RequestLine] = []
    for text in written:
        hit = _LINE.match(text)
        if hit:
            found.append(RequestLine(id=hit.group(1), text=hit.group(2).strip()))
    return found


def _decisions(doc: markdown.MarkdownDoc, known: set[str]) -> list[Decision]:
    section = doc.find_section("Architecture Decisions")
    found: list[Decision] = []
    for part in (section.walk() if section is not None else []):
        for bullet in part.bullets:
            first = " ".join(bullet.text.split())
            name = first.replace("*", "")[:60]
            hit = _DECISION.match(first)
            if hit is None:
                raise ConfigError(
                    f"decision '{name}' names no request line: write it as `D<n> (R<n>, ...)` "
                    "under `## Architecture Decisions`"
                )
            lines = [name.strip() for name in (hit.group("lines") or "").split(",") if name.strip()]
            if not lines:
                raise ConfigError(f"decision {hit.group('id')} names no request line")
            missing = [name for name in lines if name not in known]
            if missing:
                raise ConfigError(
                    f"decision {hit.group('id')} names {', '.join(missing)}, which the outcome does not hold"
                )
            found.append(Decision(id=hit.group("id"), text=hit.group("text").strip() or first, lines=lines))
    return found


def _tradeoffs(doc: markdown.MarkdownDoc) -> list[str]:
    section = doc.find_section("Non-Goals")
    if section is None:
        return []
    if section.bullets:
        return [" ".join(bullet.text.split()) for bullet in section.bullets]
    return [raw.strip() for raw in section.body.splitlines() if raw.strip()]


@blueprint.node
def read_request(logger: logging.Logger, milestone: str) -> Request:
    """Read the request lines, the decisions, its areas' included, and the accepted tradeoffs of a milestone folder."""
    doc = read_doc(Path(milestone) / "milestone.md")
    lines = _outcome_lines(doc)
    if not lines:
        raise ConfigError(
            "the milestone's `## Outcome` holds no numbered outcome: write one `- R1. <what becomes true>` point per outcome"
        )
    known = {line.id for line in lines}
    pages = [doc, *(read_doc(page) for page in milestone_areas.area_pages(Path(milestone)))]
    decisions = [decision for page in pages for decision in _decisions(page, known)]
    repeated = sorted(name for name, held in Counter(d.id for d in decisions).items() if held > 1)
    if repeated:
        raise ConfigError(f"decision {', '.join(repeated)} is written twice: number the decisions once across the areas")
    logger.info("request of %d line(s) and %d decision(s)", len(lines), len(decisions))
    technical = (doc.frontmatter or {}).get("kind") == registry.MILESTONE_TECHNICAL
    return Request(lines=lines, decisions=decisions, tradeoffs=_tradeoffs(doc), technical=technical)


def request_text(request: Request, lines: list[str] | None = None) -> str:
    """The request as a prompt reads it, limited to `lines` and the decisions that serve them when given."""
    kept = [line for line in request.lines if lines is None or line.id in lines]
    ids = {line.id for line in kept}
    decisions = [d for d in request.decisions if lines is None or ids.intersection(d.lines)]
    parts = [_TECHNICAL, ""] if request.technical else []
    parts += ["Request lines:", *(f"- {line.id}. {line.text}" for line in kept)]
    parts += ["", "Decisions:", *(f"- {d.id} ({', '.join(d.lines)}). {d.text}" for d in decisions)] if decisions else []
    if lines is None and request.tradeoffs:
        parts += ["", "Accepted tradeoffs:", *(f"- {t}" for t in request.tradeoffs)]
    return "\n".join(parts)


__all__ = ["load_milestone", "pick_milestone", "read_request", "request_text", "select_milestone", "undelivered_places"]
