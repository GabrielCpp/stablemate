"""How a finished book reaches git."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.kit import commit_returning_refusal
from workhorse_workflows.kit.agent_files import render_agent_files_returning_failure
from workhorse_workflows.kit.book_files import book_pathspecs, left_behind, left_behind_refusal, stageable
from workhorse_workflows.kit.commit_checks import declared_checks_failure, unstage_paths
from workhorse_workflows.okf_book.nodes._blueprint import blueprint


def commit_subject(service: str, fresh: bool) -> str:
    return f"docs({service}): write the {service} book" if fresh else f"docs({service}): catch the {service} book up with the app"


def _not_refused(_logger: logging.Logger, *_args: object) -> str:
    return ""


@blueprint.node(stub=_not_refused)
def commit_checks(logger: logging.Logger, root: Path, module: str, message: str) -> str:
    """Say what the repository's commit checks refuse in the book, before the time of a play is spent on it."""
    del logger
    failure = render_agent_files_returning_failure(root)
    if failure:
        return failure
    staged = tuple(stageable(root, book_pathspecs(root, module)))
    failure = declared_checks_failure(root, message, staged)
    unstage_paths(root, staged)
    return failure


@blueprint.node(stub=_not_refused)
def commit_book(logger: logging.Logger, root: Path, module: str, message: str) -> str:
    """Commit the book's own files, and say what refused the commit or which of its files it left out."""
    del logger
    pathspecs = book_pathspecs(root, module)
    staged = tuple(stageable(root, pathspecs))
    refusal = declared_checks_failure(root, message, staged) or commit_returning_refusal(root, message, *staged)
    return refusal or left_behind_refusal(left_behind(root, pathspecs))
