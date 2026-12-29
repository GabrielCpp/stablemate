"""Close the run: check the written milestone and move it from approved to authored."""
from __future__ import annotations

import logging
import re

from ostler import doctor, milestone_split, milestone_target
from ostler.milestones import MilestoneSelectionError
from pydantic import BaseModel, Field
from workhorse.pyflow import WorkflowFailed, dry_run
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.request.request import pick_milestone
from workhorse_workflows.kit import commit_paths
from workhorse_workflows.kit.paths import artifacts_root, ostler_for

_STATUS = re.compile(r"(?m)^status\s*:.*$")


@dry_run(name="", status="authored")
class Authored(BaseModel):
    """The milestone the run closed."""

    name: str = Field(description="The milestone's name.")
    status: str = Field(description="The milestone's status after the run.")


@blueprint.node
def close_milestone(logger: logging.Logger, milestone: str, repo_dir: str = "", amend: bool = False) -> Authored:
    """Run ostler's milestone and lossless target-split checks, mark the milestone authored and commit it."""
    okf = ostler_for(repo_dir).reload()
    try:
        found = pick_milestone(okf, milestone, amend=amend)
    except MilestoneSelectionError as exc:
        raise WorkflowFailed(str(exc)) from exc
    if not found.epics:
        raise WorkflowFailed(f"milestone '{found.name}' lists no epics")
    report = doctor.run(okf.graph, check_schema=False, milestone_filter=found.name)
    errors = [f"[{f.code}] ({f.epic or f.ref}) {f.message}" for f in report.findings if f.severity == "error"]
    if errors:
        raise WorkflowFailed(f"ostler reports errors on milestone '{found.name}':\n" + "\n".join(errors))
    if milestone_target.has_target(found.path.parent):
        split = milestone_split.check_split(okf.graph, found.name)
        if not split.ok:
            raise WorkflowFailed(
                f"ostler split check failed on milestone '{found.name}':\n"
                + "\n".join(f"- {err}" for err in split.errors)
            )
    text = found.path.read_text(encoding="utf-8")
    front, marker, body = text.removeprefix("---\n").partition("\n---")
    if not marker:
        raise WorkflowFailed(f"milestone '{found.name}' has no closed front matter")
    updated, count = _STATUS.subn("status: authored", front, count=1)
    if count != 1:
        raise WorkflowFailed(f"milestone '{found.name}' has no status field to advance")
    found.path.write_text(f"---\n{updated}{marker}{body}", encoding="utf-8")
    commit_paths(artifacts_root(), f"author: milestone {found.name} authored", str(found.path))
    logger.info("milestone %s is authored", found.name)
    return Authored(name=found.name, status="authored")


__all__ = ["Authored", "close_milestone"]
