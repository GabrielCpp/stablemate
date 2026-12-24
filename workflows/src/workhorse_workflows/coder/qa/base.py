"""The books as they stood at story start, played against the story's app, and the review file that judges them."""
from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

from workhorse_workflows.coder.qa.decisions import book_decisions
from workhorse_workflows.coder.qa.dependents import BASE_FILE, DEPENDENTS_OUT, play_dependents
from workhorse_workflows.coder.qa.nodes import AFFECTED_USAGE_EXIT, CELLS_OUT, book_plan, book_run
from workhorse_workflows.coder.qa.reports import DISAGREES_EXIT
from workhorse_workflows.coder.qa.review import by_criterion, by_flag, by_red, red_label
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import (
    BasePlay,
    BaseRed,
    BaseVerdict,
    BookPlay,
    FlagDifference,
    FlagVerdict,
    ReviewVerdict,
)

REVIEW_FILE = "qa-review.md"
BASE_OUT = Path("qa") / "base"
FAILED_JOURNEY = "## FAIL "
FAILED_CALLS = "## Failures"


def _cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def criterion_label(number: int, text: str) -> str:
    """How the review file names one acceptance criterion."""
    return f"{number}. {_cell(text)}"


@blueprint.node
def play_base(
    logger: logging.Logger,
    services: list[str],
    copy: str,
    spec_dir: str,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> BasePlay:
    """Play the story's selection and the cells of its decisions on each covered book as it stands before anyone judges it, against the story's app, and keep the red plays in `qa-base.json`. A red step is a behaviour the story broke or a step the book had wrong from the start. A journey that outlives its own limit is stopped, never red, and so is a play the book refused to start. A story plays its base once: a kept file is read back, never played again."""
    kept = Path(spec_dir) / BASE_FILE
    if kept.is_file():
        return BasePlay.model_validate_json(kept.read_text(encoding="utf-8"))
    out = Path(spec_dir) / BASE_OUT
    shutil.rmtree(out, ignore_errors=True)
    reds: list[BaseRed] = []
    unjudged: list[str] = []
    stopped: list[str] = []
    for name in services:
        plan = book_plan(logger, name, spec_dir, story_slug=story_slug, story_id=story_id, repo_dir=repo_dir, workspace=workspace)
        if plan.exit_code == AFFECTED_USAGE_EXIT:
            stopped.append(f"{name}: the selection refused the unedited book: {_why_refused(plan.output)}")
            continue
        titles, calls = (plan.direct_journeys, plan.direct_only) if plan.direct else (plan.by_journey, plan.only)
        cells = book_decisions(logger, name, spec_dir, story_slug=story_slug, story_id=story_id, repo_dir=repo_dir, workspace=workspace).cells
        if not titles and not calls and not cells:
            continue
        folder = out / name
        laps: list[tuple[Path, list[str], list[str], dict[str, str]]] = [(folder, calls, titles, {})]
        laps += [(folder / CELLS_OUT / module, [], [], {module: listing}) for module, listing in cells.items()]
        for reports, only, journeys, listed in laps:
            play = book_run(
                logger, name, only, copy, str(folder), journeys, True,
                repo_dir=repo_dir, direct=plan.direct, workspace=workspace, cells=listed,
            )
            stopped += [f"{name}: {title} outlived its own limit" for title in play.timeouts]
            if play.exit_code not in (0, DISAGREES_EXIT):
                stopped.append(f"{name}: {_why_refused(play.output)}")
            elif play.exit_code:
                reds.extend(_red_plays(name, reports) or ([] if play.timeouts else [BaseRed(service=name, report=str(reports))]))
        calling = play_dependents(logger, name, plan.dependents, copy, str(folder), services, stop=False, repo_dir=repo_dir, workspace=workspace)
        unjudged += calling.owed
        stopped += [f"{title} outlived its own limit" for title in calling.timeouts]
        for module in calling.red:
            late = any(title.startswith(f"{module}: ") for title in calling.timeouts)
            reds.extend(_red_plays(module, folder / DEPENDENTS_OUT / module) or ([] if late else [BaseRed(service=module, report=str(folder / DEPENDENTS_OUT / module))]))
    logger.info("the books as they stood at story start played %d red play(s)", len(reds))
    result = BasePlay(played=True, reds=reds, unjudged=unjudged, stopped=stopped)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return result


@blueprint.node
def read_base_play(logger: logging.Logger, spec_dir: str) -> BasePlay:
    """The red plays the story's base play kept, or an empty play when the story never played its base."""
    kept = Path(spec_dir) / BASE_FILE
    if not kept.is_file():
        return BasePlay()
    return BasePlay.model_validate_json(kept.read_text(encoding="utf-8"))


def criterion_rows(folder: Path) -> list[tuple[str, str]]:
    """Each acceptance criterion of the `qa-review.md` in `folder` with its verdict, or none when no review was written."""
    try:
        text = (folder / REVIEW_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    table = text.split("\n## ", 1)[0]
    rows = [re.split(r"(?<!\\)\|", line) for line in table.splitlines() if re.match(r"\| \d+\. ", line)]
    return [(row[1].strip(), row[2].strip()) for row in rows]


def _why_refused(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return next((line for line in reversed(lines) if line.startswith("error: ")), lines[0] if lines else "no output")


def _red_plays(service: str, folder: Path) -> list[BaseRed]:
    """The failed journeys and failed call plays the reports under `folder` name."""
    reds: list[BaseRed] = []
    for report in sorted(folder.rglob("*.md")):
        lines = report.read_text(encoding="utf-8").splitlines()
        reds += [BaseRed(service=service, journey=line.removeprefix(FAILED_JOURNEY).strip(), report=str(report)) for line in lines if line.startswith(FAILED_JOURNEY)]
        if FAILED_CALLS in lines:
            reds.append(BaseRed(service=service, report=str(report)))
    return reds


@blueprint.node
def write_qa_review(
    logger: logging.Logger,
    spec_dir: str,
    criteria: list[str],
    verdicts: list[ReviewVerdict],
    reds: list[BaseRed] | None = None,
    base_verdicts: list[BaseVerdict] | None = None,
    flags: list[FlagDifference] | None = None,
    flag_verdicts: list[FlagVerdict] | None = None,
) -> BookPlay:
    """Write `qa-review.md` in the spec dir from the checker's verdicts, one row per acceptance criterion, then one row per red play of the books as they stood at story start and one per declared flag difference, with no agent involved."""
    held = by_criterion(verdicts, len(criteria))
    rows = [
        f"| {criterion_label(n, text)} | {held[n].verdict if n in held else 'none'} | {_cell(held[n].evidence) if n in held else ''} |"
        for n, text in enumerate(criteria, 1)
    ]
    lines = ["# QA review", "", "| criterion | verdict | evidence |", "| --- | --- | --- |", *rows]
    if reds:
        judged = by_red(base_verdicts or [], len(reds))
        lines += [
            "",
            "## What the books held before the story",
            "",
            "| red play | verdict | evidence |",
            "| --- | --- | --- |",
            *(
                f"| {n}. {_cell(red_label(red))} | {judged[n].verdict if n in judged else 'none'} | {_cell(judged[n].evidence) if n in judged else ''} |"
                for n, red in enumerate(reds, 1)
            ),
        ]
    if flags:
        flagged = by_flag(flag_verdicts or [], len(flags))
        lines += [
            "",
            "## Flag differences the book declares",
            "",
            "| flag difference | verdict | evidence |",
            "| --- | --- | --- |",
            *(
                f"| {n}. {_cell(flag.service)}: {_cell(flag.line)} | {flagged[n].verdict if n in flagged else 'none'} | {_cell(flagged[n].evidence) if n in flagged else ''} |"
                for n, flag in enumerate(flags, 1)
            ),
        ]
    target = Path(spec_dir) / REVIEW_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("wrote the verdicts on %d criteria to %s", len(criteria), target)
    return BookPlay(exit_code=0, output=str(target))


__all__ = ["BASE_FILE", "BASE_OUT", "REVIEW_FILE", "criterion_label", "play_base", "read_base_play", "write_qa_review"]
