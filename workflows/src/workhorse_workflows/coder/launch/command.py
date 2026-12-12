"""The `coder` distribution's composition root — nothing else."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.coder.book_qa.book_qa import BookQa
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.scenario_qa.scenario_qa import ScenarioQa
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.settle.flow import Settle
from workhorse_workflows.coder.ship.ship import Ship
from workhorse_workflows.coder.spec.spec import Spec
from workhorse_workflows.coder.replan.replan import Replan
from workhorse_workflows.coder import blueprint

workflow = (
    Registry("coder", package="workhorse_workflows.coder")
    .add_blueprints(blueprint)
    .add_flows(
        dev=Dev,
        scenario_qa=ScenarioQa,
        book_qa=BookQa,
        settle=Settle,
        ship=Ship,
        resolve=Resolve,
        review=Review,
        spec=Spec,
        replan=Replan,
    )
)
main = console_script(workflow.entry_point(Coder))


__all__ = ["Coder", "main", "workflow"]
