"""Where a book stands when the run reaches it."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from ostler.environments.spec import STACK_DIRS
from ostler.layered.shelf import is_layered
from workhorse_workflows.kit.book_files import book_pathspecs, left_behind
from workhorse_workflows.okf_book.nodes._blueprint import blueprint
from workhorse_workflows.okf_book.nodes.commands import checked

STAYS = ("decisions", *STACK_DIRS)
OLD_BOOK = "old"
FRESH_MARK = "fresh"
NO_BOOK = "This service has no book in this form yet."


class Opening(BaseModel):
    """Where the book stands: what is red in it, and whether some of it is not committed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    red: str = ""
    uncommitted: bool = False


def _no_book_in_dry_run(_logger: logging.Logger, *_args: object) -> Opening:
    return Opening(red=NO_BOOK)


def written_whole(records: Path) -> bool:
    """Whether this run writes the whole book, having found none in this form."""
    return (records / FRESH_MARK).exists()


def notes_of(records: Path) -> str:
    """The folder of the older book this run set aside, empty when there was none."""
    aside = records / OLD_BOOK
    return str(aside) if aside.exists() else ""


def _set_aside(folder: Path, aside: Path) -> None:
    if not aside.exists():
        half = aside.with_name(f"{aside.name}.half")
        shutil.rmtree(half, ignore_errors=True)
        _ = shutil.copytree(folder, half)
        _ = half.rename(aside)
    for child in folder.iterdir():
        if child.is_dir() and child.name not in STAYS:
            shutil.rmtree(child)
        elif child.is_file():
            child.unlink()


@blueprint.node(stub=_no_book_in_dry_run)
def open_book(logger: logging.Logger, root: Path, module: str, app: Path, records: Path) -> Opening:
    """Say where the book stands, after a book in an older form is moved to the run's folder with its decisions and its stack left in place."""
    folder, aside, mark = root.joinpath(*module.split(".")), records / OLD_BOOK, records / FRESH_MARK
    if not mark.exists() and not is_layered(folder):
        records.mkdir(parents=True, exist_ok=True)
        if any(folder.rglob("*.py")):
            _set_aside(folder, aside)
            logger.info("moved the older book %s to %s", folder, aside)
        _ = mark.write_text("", encoding="utf-8")
    if not is_layered(folder):
        return Opening(red=NO_BOOK)
    said = checked(logger, root, module, app)
    return Opening(
        red=said.output if said.exit_code else "",
        uncommitted=bool(left_behind(root, book_pathspecs(root, module))),
    )
