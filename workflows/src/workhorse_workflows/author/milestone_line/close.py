"""Close the run: check the written milestone and move it from approved to authored."""
from __future__ import annotations

import logging
import re

from ostler import doctor
from ostler.milestones import MilestoneSelectionError
from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.author import blueprint
from workhorse_workflows.kit import commit_paths
from workhorse_workflows.kit.paths import artifacts_root, ostler_for

_STATUS = re.compile(r"(?m)^status\s*:.*$")


@dry_run(name="", status="authored")
class Authored(BaseModel):
    """The milestone the run closed."""

    name: str = Field(description="The milestone's name.")
    status: str = Field(description="The milestone's status after the run.")


@blueprint.node
def close_milestone(logger: logging.Logger, repo_dir: str = "") -> Authored:
    """Run ostler's milestone check, mark the approved milestone authored and commit it."""
    okf = ostler_for(repo_dir).reload()
    try:
        milestone = okf.approved_milestone()
    except MilestoneSelectionError as exc:
        raise WorkflowFailed(str(exc)) from exc
    if not milestone.epics:
        raise WorkflowFailed(f"milestone '{milestone.name}' lists no epics")
    report = doctor.run(okf.graph, check_schema=False, milestone_filter=milestone.name)
    errors = [f"[{f.code}] ({f.epic or f.ref}) {f.message}" for f in report.findings if f.severity == "error"]
    if errors:
        raise WorkflowFailed(f"ostler reports errors on milestone '{milestone.name}':\n" + "\n".join(errors))
    text = milestone.path.read_text(encoding="utf-8")
    front, marker, body = text.removeprefix("---\n").partition("\n---")
    if not marker:
        raise WorkflowFailed(f"milestone '{milestone.name}' has no closed front matter")
    updated, count = _STATUS.subn("status: authored", front, count=1)
    if count != 1:
        raise WorkflowFailed(f"milestone '{milestone.name}' has no status field to advance")
    milestone.path.write_text(f"---\n{updated}{marker}{body}", encoding="utf-8")
    commit_paths(artifacts_root(), f"author: milestone {milestone.name} authored", str(milestone.path))
    logger.info("milestone %s is authored", milestone.name)
    return Authored(name=milestone.name, status="authored")


__all__ = ["Authored", "close_milestone"]
