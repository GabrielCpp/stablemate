"""The `coder` distribution's composition root — nothing else."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.coder.book_qa import BookQa
from workhorse_workflows.coder.fix_ci import FixCi
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.qa import ScenarioQa
from workhorse_workflows.coder.resolve import Resolve
from workhorse_workflows.coder.review import Review
from workhorse_workflows.coder.settle import Settle
from workhorse_workflows.coder.ship import Ship
from workhorse_workflows.coder.spec import Spec
from workhorse_workflows.coder.replan import Replan
from workhorse_workflows.coder.shared.blueprint import blueprint

workflow = (
    Registry("coder", package=__package__)
    .add_blueprints(blueprint)
    .add_flows(
        dev=Dev,
        scenario_qa=ScenarioQa,
        book_qa=BookQa,
        fix_ci=FixCi,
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
