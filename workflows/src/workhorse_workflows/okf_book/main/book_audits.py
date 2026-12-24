"""What the readers the owner sent through the book wrote, and what the owner still owes on it."""
from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from workhorse_workflows.okf_book.main.models import Findings
from workhorse_workflows.okf_book.shared.blueprint import blueprint

AUDITS = 3


class BookAudits(BaseModel):
    """How many readers compared the book with the code, the holes the last one found, and what the owner owes before the book is played."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    readers: int = 0
    holes: tuple[str, ...] = ()
    owed: str = ""


def _read_in_dry_run(_logger: logging.Logger, *_args: object) -> BookAudits:
    return BookAudits(readers=1)


@blueprint.node(stub=_read_in_dry_run)
def book_audits(logger: logging.Logger, folder: Path, roots: tuple[Path, ...]) -> BookAudits:
    """Read what the last reader of the book wrote, and say what the owner owes: a first reader, a findings file that can be read, or a new reader after holes."""
    files = sorted((file for file in folder.glob("*.json") if file.stem.isdigit()), key=lambda file: int(file.stem))
    if not files:
        return BookAudits(owed=f"No reader has compared the book with the app's code: `{folder}/` holds no findings file. Have a subagent audit the book, and close each hole it finds.")
    last = files[-1]
    try:
        findings = Findings.model_validate_json(last.read_text(encoding="utf-8"))
    except ValidationError as bad:
        return BookAudits(readers=len(files), owed=f"`{last}` is not in the form the `ostler-book-audit` skill gives:\n\n{bad}\n\nHave its reader write it again.")
    holes = tuple(str(hole) for hole in findings.standing_on(*roots))
    logger.info("reader %d of the book found %d holes", len(files), len(holes))
    if holes and len(files) < AUDITS:
        listed = "\n".join(f"- {hole}" for hole in holes)
        return BookAudits(readers=len(files), holes=holes, owed=f"The last reader found these holes, and nobody compared the book again after it:\n\n{listed}\n\nClose each one, then have a new subagent audit the book.")
    return BookAudits(readers=len(files), holes=holes)
