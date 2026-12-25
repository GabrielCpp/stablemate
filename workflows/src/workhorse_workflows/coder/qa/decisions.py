"""The decisions a story's change touched: the inputs a changed screen decides on that no condition reads, the cells to play for its decisions, and the flag differences the plays declared."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from ostler.book.cellselect import PLAYED, UNREACHED
from ostler.book.change import Reading, change_in
from ostler.book.parity import SECTION
from ostler.layered.shelf import is_layered
from ostler.servicebook.loading import is_new_form
from workhorse_workflows.coder.qa.apps import book_modules, module_name, service_app
from workhorse_workflows.coder.qa.nodes import BOOK_OUT, CELLS_OUT, play_tool, story_reading
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import BookDecisions, BookPlay, FlagDifference, FlagDifferences
from workhorse_workflows.kit import find_book_root

GAP_HEADING = re.compile(r"^## Inputs an? .*decides? on\b")
GAP_LINE = re.compile(r"^- (?P<screen>[^:]+): .+ at (?P<path>\S+):\d+$")
UNUSABLE_EXIT = 2


def _section(text: str, heading: str | re.Pattern[str]) -> list[str]:
    inside = False
    found: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            inside = bool(heading.match(line)) if isinstance(heading, re.Pattern) else line.strip() == heading
        elif inside and line.startswith("- "):
            found.append(line[2:].strip())
    return found


def parse_gaps(text: str) -> list[tuple[str, str, str]]:
    """The screen or endpoint, the file and the line of each input `ostler book missing` lists under the inputs one decides on."""
    found: list[tuple[str, str, str]] = []
    for entry in _section(text, GAP_HEADING):
        matched = GAP_LINE.match(f"- {entry}")
        if matched:
            found.append((matched["screen"], matched["path"], entry))
    return found


def parse_cells(text: str) -> tuple[list[str], list[str], frozenset[str]]:
    """The cells to play and the combinations no scene reaches that `ostler book cells` printed, and the screens whose decisions the change touched."""
    played, unreached = _section(text, PLAYED), _section(text, UNREACHED)
    screens = {
        where.split(" ", 1)[0]
        for entry in (*played, *unreached)
        for where in entry.rsplit(" (", 1)[-1].rstrip(")").split(", ")
        if " (" in entry
    }
    return [e.rsplit(" (", 1)[0] for e in played], [e.rsplit(" (", 1)[0] for e in unreached], frozenset(screens)


def parse_flag_differences(text: str) -> list[str]:
    """The lines of the differences a report declares under `## Flag differences the book declares`."""
    return _section(text, SECTION)


def changed_paths(logger: logging.Logger, app: str, base: str, story: str) -> frozenset[str]:
    """The files of the app the story's change touched, relative to its root."""
    try:
        change = change_in(app, Reading(base=base, story=story, since=base or None), (".",))
    except subprocess.CalledProcessError as exc:
        logger.warning("the change in %s could not be read: %s", app, exc)
        return frozenset()
    return frozenset([*change.spans, *change.untracked])


def gaps_text(held: BookDecisions) -> str:
    """What the builder's next turn reads about the inputs its changed screens decide on that no condition reads."""
    listing = "\n".join(f"- {gap}" for gap in held.gaps)
    return (
        f"The story changed screens that decide on inputs the book does not model:\n\n{listing}\n\n"
        "State each input in a phase condition, a list or a scene the book reads, so a play reaches both outcomes."
    )


@blueprint.node
def book_decisions(
    logger: logging.Logger,
    service: str,
    spec_dir: str,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
    ask: Callable[..., BookPlay] | None = None,
) -> BookDecisions:
    """List the cells of the decisions the story's change touched with `ostler book cells`, keep each module's listing in the spec dir for the play, and name the inputs of the touched screens that `ostler book missing` says no condition reads. A book of the three-layer form keeps no listing: its cells are the cases of the calls the selection already plays. A command the tool cannot answer leaves that service with no cells and no gap."""
    sa = service_app(repo_dir, workspace, service)
    if sa is None:
        return BookDecisions(service=service)
    root = find_book_root(repo_dir)
    modules = book_modules(root, sa.package, service) or (module_name(sa.package, service),)
    for module in modules:
        shutil.rmtree(Path(spec_dir) / BOOK_OUT / CELLS_OUT / module, ignore_errors=True)
    base, story = story_reading(logger, sa.app, story_slug, story_id)
    if not base and not story:
        logger.info("no story base for %s: the cells of its decisions are not selected", service)
        return BookDecisions(service=service)
    app = str(sa.app)
    held = BookDecisions(service=service)
    changed = changed_paths(logger, app, base, story)
    for module in modules:
        argv = [sys.executable, "-m", "ostler.book", "cells", module, "--app", app, *(["--since", base] if base else []), *(["--story", story] if story else [])]
        done = (ask or play_tool)(argv, sa.cwd, whole=True)
        logger.info("book cells of %s exited %d", module, done.exit_code)
        if done.exit_code:
            logger.warning("the cells of %s are not selected: %s", module, done.output)
            continue
        text = done.output
        played, unreached, screens = parse_cells(text)
        held.played += played
        held.unreached += unreached
        folder = root.joinpath(*module.split("."))
        if played and not is_layered(folder) and not is_new_form(folder / "service.py"):
            listing = Path(spec_dir) / BOOK_OUT / CELLS_OUT / f"{module}.cells.md"
            listing.parent.mkdir(parents=True, exist_ok=True)
            listing.write_text(text, encoding="utf-8")
            held.cells[module] = str(listing)
        missing = (ask or play_tool)([sys.executable, "-m", "ostler.book", "missing", module, "--app", app], sa.cwd, whole=True)
        logger.info("book missing of %s exited %d", module, missing.exit_code)
        if missing.exit_code == UNUSABLE_EXIT:
            logger.warning("the inputs of %s are not judged: %s", module, missing.output)
            continue
        held.gaps += [entry for screen, path, entry in parse_gaps(missing.output) if (screen in screens or path in changed) and entry not in held.gaps]
    return held


@blueprint.node
def read_flag_differences(logger: logging.Logger, spec_dir: str) -> FlagDifferences:
    """The flag differences the plays of the cells declared, read from the reports under `qa/book/cells`, one entry per line in the order of the modules."""
    found: list[FlagDifference] = []
    for report in sorted((Path(spec_dir) / BOOK_OUT / CELLS_OUT).glob("*/*.md")):
        found += [
            FlagDifference(service=report.parent.name, line=line, report=str(report))
            for line in parse_flag_differences(report.read_text(encoding="utf-8"))
        ]
    logger.info("the plays of the cells declared %d flag difference(s)", len(found))
    return FlagDifferences(differences=found)


__all__ = ["book_decisions", "gaps_text", "parse_cells", "parse_flag_differences", "parse_gaps", "read_flag_differences"]
