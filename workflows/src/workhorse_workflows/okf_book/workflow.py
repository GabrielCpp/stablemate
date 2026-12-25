"""The okf-book distribution's composition root: nothing else."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.kit.leased_env import holding_its_copies
from workhorse_workflows.okf_book.flow import KeepBooks
from workhorse_workflows.okf_book.nodes._blueprint import blueprint

workflow = Registry("okf-book", package=__package__).add_blueprints(blueprint)
main = holding_its_copies(console_script(workflow.entry_point(KeepBooks)))

__all__ = ["KeepBooks", "main", "workflow"]
