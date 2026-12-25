"""The books that reach a call the story changed, in this product or another: screens that ask it and services that
call it. Their users meet the change though their code did not change, so each plays the interactions and calls that
reach it, against the story's copy."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder.qa.apps import covered_modules
from workhorse_workflows.coder.qa.nodes import book_run
from workhorse_workflows.coder.qa.reports import DISAGREES_EXIT, why_refused
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import DependentBook, DependentPlays

DEPENDENTS_OUT = "dependents"


@blueprint.node
def play_dependents(
    logger: logging.Logger,
    service: str,
    dependents: list[DependentBook],
    copy: str,
    out_dir: str,
    covered: list[str],
    repo_dir: str = "",
    workspace: str = "",
) -> DependentPlays:
    """Play each dependent book's interactions and calls that reach a changed call of `service`. A covered service's book plays its own selection, so it is left out. A book no play reaches is owed, and so is a play that ended without a verdict, because the copy may not serve that app."""
    own = covered_modules(covered, repo_dir, workspace)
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
        elif play.exit_code:
            found.timeouts += [f"{held.book}: {title}" for title in play.timeouts]
            found.red.append(held.book)
    return found


__all__ = ["DEPENDENTS_OUT", "play_dependents"]
