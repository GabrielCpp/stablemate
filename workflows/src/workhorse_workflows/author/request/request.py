"""The approved milestone, and the request it holds."""
from __future__ import annotations

import logging
import re
from collections import Counter
from pathlib import Path

from ostler import markdown, milestone_areas
from ostler.milestones import MilestoneSelectionError
from ostler.model import read_doc
from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.request.value import Decision, Milestone, Request, RequestLine
from workhorse_workflows.kit.paths import ostler_for

_LINE = re.compile(r"^(R\d+)\.\s*(\S.*)$")
_DECISION = re.compile(r"^\**\s*(?P<id>D\d+)\b\s*(?:\((?P<lines>[^)]*)\))?\s*\**[.:]?\**\s*(?P<text>.*)$")


@blueprint.node
def select_milestone(logger: logging.Logger, repo_dir: str = "") -> Milestone:
    """Find the one approved milestone and refuse it when ostler reports an error on it."""
    okf = ostler_for(repo_dir)
    try:
        milestone = okf.approved_milestone()
    except MilestoneSelectionError as exc:
        raise ConfigError(f"author needs exactly one approved milestone: {exc}") from exc
    errors = [f for f in okf.milestone_readiness(milestone.name) if f.severity == "error"]
    if errors:
        listed = "\n".join(f"- [{f.code}] {f.message}" for f in errors)
        raise ConfigError(f"ostler reports errors on milestone '{milestone.name}':\n{listed}")
    logger.info("authoring milestone %s", milestone.name)
    return Milestone(name=milestone.name, folder=milestone.path.parent.resolve().as_posix())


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
    return Request(lines=lines, decisions=decisions, tradeoffs=_tradeoffs(doc))


def request_text(request: Request, lines: list[str] | None = None) -> str:
    """The request as a prompt reads it, limited to `lines` and the decisions that serve them when given."""
    kept = [line for line in request.lines if lines is None or line.id in lines]
    ids = {line.id for line in kept}
    decisions = [d for d in request.decisions if lines is None or ids.intersection(d.lines)]
    parts = ["Request lines:", *(f"- {line.id}. {line.text}" for line in kept)]
    parts += ["", "Decisions:", *(f"- {d.id} ({', '.join(d.lines)}). {d.text}" for d in decisions)] if decisions else []
    if lines is None and request.tradeoffs:
        parts += ["", "Accepted tradeoffs:", *(f"- {t}" for t in request.tradeoffs)]
    return "\n".join(parts)


__all__ = ["read_request", "request_text", "select_milestone"]
