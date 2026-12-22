"""The `coder` distribution's composition root — nothing else."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.join.join import Join
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.settle.flow import Settle
from workhorse_workflows.coder.ship.ship import Ship
from workhorse_workflows.coder.spec.spec import Spec
from workhorse_workflows.coder import blueprint
from workhorse_workflows.kit.leased_env import holding_its_copies

workflow = (
    Registry("coder", package="workhorse_workflows.coder")
    .add_blueprints(blueprint)
    .add_flows(
        dev=Dev,
        join=Join,
        qa=Qa,
        settle=Settle,
        ship=Ship,
        resolve=Resolve,
        review=Review,
        spec=Spec,
    )
)
main = holding_its_copies(console_script(workflow.entry_point(Coder)))


__all__ = ["Coder", "main", "workflow"]
