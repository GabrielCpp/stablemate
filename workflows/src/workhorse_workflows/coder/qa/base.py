"""The play of everything a branch affects, for a join, and the file of the reviewer's verdicts."""
from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

from ostler.layered.shelf import is_layered
from workhorse_workflows.coder.qa.apps import book_dir, service_package
from workhorse_workflows.coder.qa.asking import read_books
from workhorse_workflows.coder.qa.dependents import DEPENDENTS_OUT, play_dependents
from workhorse_workflows.coder.qa.health import core_spine_entries
from workhorse_workflows.coder.qa.nodes import AFFECTED_USAGE_EXIT, CELLS_OUT, book_run
from workhorse_workflows.coder.qa.reports import DISAGREES_EXIT, why_refused
from workhorse_workflows.coder.review.verdict import by_criterion
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import (
    BasePlay,
    BaseRed,
    BookPlay,
    ReviewVerdict,
    StackTarget,
)
from workhorse_workflows.kit import find_book_root

REVIEW_FILE = "qa-review.md"
BASE_FILE = "qa-base.json"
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
    stack: StackTarget,
    spec_dir: str,
    repo_dir: str = "",
    workspace: str = "",
) -> BasePlay:
    """Play what the branch affects and the cells of its decisions on each covered book, and keep the red plays in `qa-base.json`. A journey that outlives its own limit is stopped, never red, and so is a play the book refused to start. A kept file is read back, never played again."""
    kept = Path(spec_dir) / BASE_FILE
    if kept.is_file():
        return BasePlay.model_validate_json(kept.read_text(encoding="utf-8"))
    out = Path(spec_dir) / BASE_OUT
    shutil.rmtree(out, ignore_errors=True)
    reds: list[BaseRed] = []
    unjudged: list[str] = []
    stopped: list[str] = []
    root = find_book_root(repo_dir)
    read = read_books(logger, services, spec_dir, repo_dir=repo_dir, workspace=workspace, checked=False)
    for name in services:
        plan = read.plans[name]
        if plan.exit_code == AFFECTED_USAGE_EXIT:
            stopped.append(f"{name}: the selection refused the unedited book: {why_refused(plan.output)}")
            continue
        titles, calls = (plan.direct_journeys, plan.direct_only) if plan.direct else (plan.by_journey, plan.only)
        package = service_package(repo_dir, workspace, name)
        spine = core_spine_entries(name, root, package=package)
        if spine:
            if is_layered(root / book_dir(package, name)):
                calls = list(dict.fromkeys([*spine, *calls]))
            else:
                titles = list(dict.fromkeys([*spine, *titles]))
        cells = read.decisions[name].cells
        if not titles and not calls and not cells:
            continue
        folder = out / name
        laps: list[tuple[Path, list[str], list[str], dict[str, str]]] = [(folder, calls, titles, {})]
        laps += [(folder / CELLS_OUT / module, [], [], {module: listing}) for module, listing in cells.items()]
        for reports, only, journeys, listed in laps:
            play = book_run(
                logger, name, only, stack.copy_of(name).lease, str(folder), journeys, True,
                repo_dir=repo_dir, direct=plan.direct, workspace=workspace, cells=listed,
            )
            stopped += [f"{name}: {title} outlived its own limit" for title in play.timeouts]
            if play.exit_code not in (0, DISAGREES_EXIT):
                stopped.append(f"{name}: {why_refused(play.output)}")
            elif play.exit_code:
                reds.extend(_red_plays(name, reports) or ([] if play.timeouts else [BaseRed(service=name, report=str(reports))]))
        calling = play_dependents(logger, name, plan.dependents, stack.copy_of(name).lease, str(folder), services, repo_dir=repo_dir, workspace=workspace)
        unjudged += calling.owed
        stopped += [f"{title} outlived its own limit" for title in calling.timeouts]
        for module in calling.red:
            late = any(title.startswith(f"{module}: ") for title in calling.timeouts)
            reds.extend(_red_plays(module, folder / DEPENDENTS_OUT / module) or ([] if late else [BaseRed(service=module, report=str(folder / DEPENDENTS_OUT / module))]))
    logger.info("the branch played %d red play(s)", len(reds))
    result = BasePlay(played=True, reds=reds, unjudged=unjudged, stopped=stopped)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return result


def criterion_rows(folder: Path) -> list[tuple[str, str]]:
    """Each acceptance criterion of the `qa-review.md` in `folder` with its verdict, or none when no review was written."""
    try:
        text = (folder / REVIEW_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    table = text.split("\n## ", 1)[0]
    rows = [re.split(r"(?<!\\)\|", line) for line in table.splitlines() if re.match(r"\| \d+\. ", line)]
    return [(row[1].strip(), row[2].strip()) for row in rows]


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
) -> BookPlay:
    """Write `qa-review.md` in the spec dir from the checker's verdicts, one row per acceptance criterion."""
    held = by_criterion(verdicts, len(criteria))
    rows = [
        f"| {criterion_label(n, text)} | {held[n].verdict if n in held else 'none'} | {_cell(held[n].evidence) if n in held else ''} |"
        for n, text in enumerate(criteria, 1)
    ]
    lines = ["# QA review", "", "| criterion | verdict | evidence |", "| --- | --- | --- |", *rows]
    target = Path(spec_dir) / REVIEW_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("wrote the verdicts on %d criteria to %s", len(criteria), target)
    return BookPlay(exit_code=0, output=str(target))


__all__ = ["BASE_FILE", "BASE_OUT", "REVIEW_FILE", "criterion_label", "play_base", "write_qa_review"]
