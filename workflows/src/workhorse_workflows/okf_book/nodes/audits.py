"""What the readers the owner sent through the book wrote, and what the owner still owes on it."""
from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError
from workhorse_workflows.okf_book.models import Findings
from workhorse_workflows.okf_book.nodes._blueprint import blueprint

READERS = 3


class Audits(BaseModel):
    """The holes the last reader found, and what the owner owes before the book is played."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    holes: tuple[str, ...] = ()
    owed: str = ""


def _read_in_dry_run(_logger: logging.Logger, *_args: object) -> Audits:
    return Audits()


@blueprint.node(stub=_read_in_dry_run)
def read_audits(logger: logging.Logger, folder: Path, app: Path) -> Audits:
    """Say what the last reader found and what the owner owes: a first reader, findings that can be read, or a new reader after holes."""
    files = sorted((file for file in folder.glob("*.json") if file.stem.isdigit()), key=lambda file: int(file.stem))
    if not files:
        return Audits(owed=f"No reader has compared the book with the app's code: `{folder}/` holds no findings.")
    last = files[-1]
    try:
        findings = Findings.model_validate_json(last.read_text(encoding="utf-8"))
    except ValidationError as bad:
        return Audits(owed=f"`{last}` is not in the form the `ostler` skill's `references/book-audit.md` gives:\n\n{bad}\n\nHave its reader write it again.")
    holes = tuple(str(hole) for hole in findings.standing_on(app))
    logger.info("reader %d of the book found %d holes", len(files), len(holes))
    if not holes or len(files) >= READERS:
        return Audits(holes=holes)
    listed = "\n".join(f"- {hole}" for hole in holes)
    return Audits(holes=holes, owed=f"The last reader found these holes, and nobody compared the book again after it:\n\n{listed}\n\nClose each one, then send a new reader.")
