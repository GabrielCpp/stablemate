"""The books of the other apps whose screens ask an endpoint the story changed. Their users meet the change though
their app's code did not change, so each plays the interactions that reach the endpoint, against the story's copy."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder.book_qa.apps import book_modules, module_name, service_app
from workhorse_workflows.coder.book_qa.nodes import TIMEOUT_EXIT, book_run
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.schemas.book_qa import BasePlay, DependentBook, DependentPlays
from workhorse_workflows.kit import find_book_root

BASE_FILE = "qa-base.json"
DEPENDENTS_OUT = "dependents"
RED = (
    "The story changed {endpoints} of `{service}`, and the `{module}` app asks it from {askers}. The play of `{module}` "
    "went red, and the story did not change that app. A red step there is a behaviour its users lose: return it as a "
    "finding of the story, with the step, the call and the answer. Edit the `{module}` book only when the story "
    "changes the endpoint's contract on purpose and its criteria say so.\n\n"
)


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
    limit_minutes: int,
    covered: list[str],
    spec_dir: str = "",
    stop: bool = True,
    repo_dir: str = "",
    workspace: str = "",
) -> DependentPlays:
    """Play each dependent book's interactions that reach a changed endpoint of `service`. A covered service's book plays its own selection, so it is left out. A play the copy could not judge within the limit is owed, because the copy may not serve that app. A book that was red in the story's base play stays red without stopping the story. With `stop`, the first other red ends the plays and comes back with its output."""
    own = _covered_modules(covered, repo_dir, workspace)
    before = _red_before(spec_dir)
    found = DependentPlays()
    for held in dependents:
        if not held.only or held.module in own:
            continue
        logger.info("playing %d interaction(s) of %s, which asks %s", len(held.only), held.module, ", ".join(held.endpoints))
        play = book_run(
            logger, service, held.only, copy, str(Path(out_dir) / DEPENDENTS_OUT / held.module), limit_minutes,
            repo_dir=repo_dir, workspace=workspace, module=held.module,
        )
        if play.exit_code == TIMEOUT_EXIT:
            found.owed.append(f"{held.module}, which asks {', '.join(held.endpoints)}: the copy could not judge its play")
        elif play.exit_code and held.module in before:
            found.owed.append(f"{held.module}, which asks {', '.join(held.endpoints)}: red before the story too")
        elif play.exit_code:
            found.red.append(held.module)
            if stop:
                text = RED.format(endpoints=", ".join(held.endpoints), service=service, module=held.module, askers=", ".join(held.askers))
                return found.model_copy(update={"exit_code": play.exit_code, "output": text + play.output})
    return found


__all__ = ["BASE_FILE", "DEPENDENTS_OUT", "play_dependents"]
