"""The questions one QA pass asks the books, answered by one process so the table of cases is built once."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import IO

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.decisions import book_decisions
from workhorse_workflows.coder.qa.nodes import ENVIRONMENT_EXIT, book_check, book_plan, said
from workhorse_workflows.coder.qa.value import BookPlay, BookReadings
from workhorse_workflows.kit.book_files import BOOK_ENV
from workhorse_workflows.kit.leased_env import child_env

ANSWERER = [sys.executable, "-m", "ostler.book.answer"]


@contextmanager
def one_process(command: list[str] | None = None) -> Iterator[Callable[..., BookPlay]]:
    """A stand-in for `play_tool` that sends every book command to one process. Hold it only while nobody edits a book."""
    with tempfile.TemporaryFile("w+", encoding="utf-8") as errors, subprocess.Popen(
        command or ANSWERER, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True, env=child_env(BOOK_ENV)
    ) as process:
        def ask(argv: list[str], cwd: Path, whole: bool = False) -> BookPlay:
            request = json.dumps({"argv": argv[argv.index("ostler.book") + 1:], "cwd": str(cwd)})
            line = _sent(process.stdin, process.stdout, request)
            if not line:
                errors.seek(0)
                return BookPlay(exit_code=ENVIRONMENT_EXIT, output=f"the book process ended with code {process.wait()}\n{errors.read()}".strip())
            reply = json.loads(line)
            return said(reply["exit"], reply["out"], reply["err"], whole)

        yield ask


def _sent(requests: IO[str] | None, replies: IO[str] | None, request: str) -> str:
    if requests is None or replies is None or requests.closed:
        return ""
    try:
        requests.write(request + "\n")
        requests.flush()
    except BrokenPipeError:
        with suppress(BrokenPipeError):
            requests.close()
        return ""
    return replies.readline()


@blueprint.node
def read_books(
    logger: logging.Logger,
    services: list[str],
    spec_dir: str,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
    checked: bool = True,
) -> BookReadings:
    """Check every covered book, then list the cells and the selection of each book that passed, so one answer names all that is red."""
    found = BookReadings()
    if not services:
        return found
    with one_process() as ask:
        if checked:
            found.checks = {
                name: book_check(logger, name, repo_dir, workspace, story_id or story_slug, story_slug=story_slug, ask=ask)
                for name in services
            }
        for name in services:
            if checked and found.checks[name].exit_code:
                continue
            held = book_decisions(logger, name, spec_dir, story_slug, story_id, repo_dir, workspace, ask=ask)
            found.decisions[name] = held
            found.plans[name] = book_plan(logger, name, spec_dir, story_slug, story_id, repo_dir, workspace, ask=ask)
    return found


__all__ = ["one_process", "read_books"]
