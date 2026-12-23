"""The okf-book distribution's composition root: nothing else."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.kit.leased_env import holding_its_copies
from workhorse_workflows.okf_book.catch_up.flow import CatchUpBooks
from workhorse_workflows.okf_book.main.python_book_flow import WritePythonBook
from workhorse_workflows.okf_book.shared.blueprint import blueprint

workflow = (
    Registry("okf-book", package=__package__)
    .add_blueprints(blueprint)
    .add_flows(python_book=WritePythonBook, catch_up=CatchUpBooks)
)
main = holding_its_copies(console_script(workflow.entry_point(WritePythonBook).queue_flow("catch_up")))

__all__ = ["CatchUpBooks", "WritePythonBook", "main", "workflow"]
