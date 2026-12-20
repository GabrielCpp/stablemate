"""The stack copy a book run leases for itself: named by its run, held by its process, released when it ends."""
from __future__ import annotations

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from workhorse_workflows.kit import find_book_package, find_book_root
from workhorse_workflows.kit.qa import runner
from workhorse_workflows.okf_book.shared.blueprint import blueprint


class BookStack(BaseModel):
    """Whether the run's stack copy is serving, or why it is not."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ready: bool
    notes: str = ""


def stack_near(repo_dir: str, services: Sequence[str]) -> str:
    """The one stack book folder covering the services, else nothing."""
    return runner.story_near(find_book_root(repo_dir), tuple(services), find_book_package(repo_dir))


def run_copy(repo_dir: str, services: Sequence[str], run_id: str) -> str:
    """The copy a run plays on: its own, named by the run, when a book declares a stack for the services, else nothing."""
    return runner.copy_lease(run_id) if stack_near(repo_dir, services) else ""


def _no_stack(_logger: logging.Logger, *_args: object) -> BookStack:
    return BookStack(ready=True, notes="dry run")


@blueprint.node(stub=_no_stack)
def book_stack_up(logger: logging.Logger, repo_dir: str, services: tuple[str, ...], lease: str) -> BookStack:
    """Bring up the copy *lease* names of the stack covering the services, or adopt it when it already serves."""
    near = stack_near(repo_dir, services)
    if not near:
        return BookStack(ready=True, notes="no book declares a stack for these services")
    status = runner.ensure_stack(logger, repo_dir=repo_dir, near=near, lease=lease, services=services)
    return BookStack(ready=status.ready in ("yes", "unneeded"), notes=status.notes)


@blueprint.node(stub=_no_stack)
def book_stack_down(logger: logging.Logger, repo_dir: str, services: tuple[str, ...], lease: str) -> BookStack:
    """Tear down the copy *lease* names, once the run that leased it is over."""
    outcome = runner.release_copy(logger, repo_dir=repo_dir, near=stack_near(repo_dir, services), lease=lease, services=services)
    return BookStack(ready=True, notes=outcome.message if outcome else "no copy to release")


__all__ = ["BookStack", "book_stack_down", "book_stack_up", "run_copy", "stack_near"]
