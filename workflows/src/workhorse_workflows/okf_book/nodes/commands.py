"""The book's own commands, which judge a book."""
from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from workhorse_workflows.kit.book_files import BOOK_ENV, book_command
from workhorse_workflows.kit.tools import run_tool
from workhorse_workflows.okf_book.nodes._blueprint import blueprint

TAIL_LINES = 200
LINE_CHARS = 2000


class Said(BaseModel):
    """What one of the book's commands said: its exit code and the tail of its output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exit_code: int
    output: str = ""


def _green(_logger: logging.Logger, *_args: object) -> Said:
    return Said(exit_code=0, output="dry run")


def _narrow(line: str) -> str:
    if len(line) <= LINE_CHARS:
        return line
    return f"{line[:LINE_CHARS]} … [{len(line) - LINE_CHARS} more characters cut]"


def _tail(text: str) -> str:
    return "\n".join(_narrow(line) for line in text.strip().splitlines()[-TAIL_LINES:])


def checked(logger: logging.Logger, root: Path, module: str, app: Path) -> Said:
    done = run_tool(book_command("check", module, "--app", str(app)), cwd=root, logger=logger, env=BOOK_ENV)
    return Said(exit_code=done.returncode, output=_tail(f"{done.stdout}\n{done.stderr}"))


@blueprint.node(stub=_green)
def check_book(logger: logging.Logger, root: Path, module: str, app: Path) -> Said:
    """Check the book, its lines read before the app last changed, and the app's files it does not name."""
    return checked(logger, root, module, app)


@blueprint.node(stub=_green)
def play_book(logger: logging.Logger, app: Path, module: str, out_dir: Path) -> Said:
    """Play the whole book against its app, from the app's checkout."""
    done = run_tool(book_command("run", module, "--out", str(out_dir)), cwd=app, logger=logger, env=BOOK_ENV)
    return Said(exit_code=done.returncode, output=_tail(f"{done.stderr}\n{done.stdout}"))
