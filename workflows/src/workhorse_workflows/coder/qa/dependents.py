"""The books that reach a call the story changed, in this product or another: screens that ask it and services that
call it. Their users meet the change though their code did not change, so each plays the interactions and calls that
reach it, against the story's copy."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder.qa.apps import book_modules, module_name, service_app
from workhorse_workflows.coder.qa.nodes import book_run
from workhorse_workflows.coder.qa.reports import DISAGREES_EXIT, why_refused
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import BasePlay, DependentBook, DependentPlays
from workhorse_workflows.kit import find_book_root

BASE_FILE = "qa-base.json"
DEPENDENTS_OUT = "dependents"
RED = (
    "The story changed `{service}`, and `{module}` reaches the change from {elements}:\n{paths}\n\nThe play of "
    "`{module}` went red, and the story did not change that app. A red step there is a behaviour its users lose: "
    "return it as a finding of the story, with the step, the call and the answer. Edit the `{module}` book only when "
    "the story changes the contract on purpose and its criteria say so.\n\n"
)
PATH_CAP = 5


def _covered_modules(names: list[str], repo_dir: str, workspace: str) -> set[str]:
    root = find_book_root(repo_dir)
    held: set[str] = set()
    for name in names:
        sa = service_app(repo_dir, workspace, name)
        if sa is not None:
            held |= set(book_modules(root, sa.package, name) or (module_name(sa.package, name),))
    return held


def _red_before(spec_dir: str) -> set[str]:
    kept = Path(spec_dir) / BASE_FILE if spec_dir else None
    if kept is None or not kept.is_file():
        return set()
    return {red.service for red in BasePlay.model_validate_json(kept.read_text(encoding="utf-8")).reds}


@blueprint.node
def play_dependents(
    logger: logging.Logger,
    service: str,
    dependents: list[DependentBook],
    copy: str,
    out_dir: str,
    covered: list[str],
    spec_dir: str = "",
    stop: bool = True,
    repo_dir: str = "",
    workspace: str = "",
) -> DependentPlays:
    """Play each dependent book's interactions and calls that reach a changed call of `service`. A covered service's book plays its own selection, so it is left out. A book no play reaches is owed, and so is a play that ended without a verdict, because the copy may not serve that app. A book that was red in the story's base play stays red without stopping the story. With `stop`, the first other red ends the plays and comes back with its output."""
    own = _covered_modules(covered, repo_dir, workspace)
    before = _red_before(spec_dir)
    found = DependentPlays()
    for held in dependents:
        if held.book in own:
            continue
        reached = f"{held.book}, which reaches the change from {', '.join(held.elements)}"
        if not held.only:
            found.owed.append(f"{reached}: no play reaches it")
            continue
        logger.info("playing %d element(s) of %s, which reaches %s", len(held.only), held.book, service)
        play = book_run(
            logger, service, held.only, copy, str(Path(out_dir) / DEPENDENTS_OUT / held.book),
            repo_dir=repo_dir, workspace=workspace, module=held.book,
        )
        if play.exit_code not in (0, DISAGREES_EXIT):
            found.owed.append(f"{reached}: its play judged nothing: {why_refused(play.output)}")
        elif play.exit_code and held.book in before:
            found.owed.append(f"{reached}: red before the story too")
        elif play.exit_code:
            found.timeouts += [f"{held.book}: {title}" for title in play.timeouts]
            found.red.append(held.book)
            if stop:
                paths = "\n".join(f"- {p}" for p in held.paths[:PATH_CAP])
                text = RED.format(service=service, module=held.book, elements=", ".join(held.elements), paths=paths)
                return found.model_copy(update={"exit_code": play.exit_code, "output": text + play.output})
    return found


__all__ = ["BASE_FILE", "DEPENDENTS_OUT", "play_dependents"]
