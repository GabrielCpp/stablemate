"""What the readers the owner sent through the app and its book wrote, and what the owner still owes on it.

An area is one part of the app. A reader of the code alone lists its behaviours in `behaviours/AREA.json`, and a reader of code and book settles each of them in `audits/AREA/N.json`.
"""
from __future__ import annotations

import logging
from pathlib import Path

from ostler.layered.sources import read as read_sources
from pydantic import BaseModel, ConfigDict, ValidationError
from workhorse_workflows.okf_book.models import AreaRead, Findings, Listed
from workhorse_workflows.okf_book.nodes._blueprint import blueprint

BEHAVIOURS = "behaviours"
AUDITS = "audits"
SHARED = "shared"
UNRUN = "unrun"
LEFT_OUT = "left out:"
NAMED = 20


class Audits(BaseModel):
    """How each area was read, and what the owner owes before the book is played."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    areas: tuple[AreaRead, ...] = ()
    owed: str = ""


class Unread(Exception):
    """What one area still owes."""


def _read_in_dry_run(_logger: logging.Logger, *_args: object) -> Audits:
    return Audits()


def _some(names: list[str]) -> str:
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    return ", ".join(names[:NAMED]) + more


def _told[T: BaseModel](kind: type[T], file: Path) -> T:
    try:
        return kind.model_validate_json(file.read_text(encoding="utf-8"))
    except ValidationError as bad:
        raise Unread(f"`{file}` is not in the form the `ostler` skill's `references/book-audit.md` gives:\n\n{bad}\n\nHave its reader write it again.") from bad


def _lists(folder: Path) -> dict[str, Listed]:
    lists = {file.stem: _told(Listed, file) for file in sorted(folder.glob("*.json"))}
    for area, listed in lists.items():
        ids = [each.id for each in listed.behaviours]
        if twice := sorted({each for each in ids if ids.count(each) > 1}):
            raise Unread(f"`{folder / area}.json` gives one id to several behaviours: {_some(twice)}.")
    return lists


def _unlisted(lists: dict[str, Listed], book: Path, folder: Path) -> str:
    """What the lists of a whole book leave out: the shared area, or a file the book itself names."""
    if SHARED not in lists:
        return f"No reader listed what every entry shares: `{folder}/{SHARED}.json` is missing."
    read = {file for listed in lists.values() for file in listed.files}
    skipped = sorted({line.pointer.split("::", 1)[0] for line in read_sources(book).lines} - read)
    return f"No list in `{folder}/` read these files of the app, which the book names in `SOURCES`: {_some(skipped)}." if skipped else ""


def _area(area: str, listed: Listed, folder: Path, app: Path, book: Path) -> AreaRead:
    """How an area was read, when its last reader settled each behaviour and found no hole."""
    files = sorted((file for file in folder.glob("*.json") if file.stem.isdigit()), key=lambda file: int(file.stem))
    if not files:
        raise Unread(f"No reader has compared the area `{area}` with the book: `{folder}/` holds no findings.")
    first, last = _told(Findings, files[0]), _told(Findings, files[-1])
    ids = [each.id for each in listed.behaviours]
    holes = last.standing_on(app)
    passed_over = [each for each in ids if each not in last.settled and each not in {hole.behaviour for hole in holes}]
    if passed_over:
        raise Unread(f"The last reader of `{area}` says nothing of these behaviours: {_some(passed_over)}. Have it finish `{files[-1]}`.")
    nowhere = [f"{each} in `{at}`" for each, at in last.settled.items() if not at.startswith(LEFT_OUT) and not (at and (book / at).is_file())]
    if nowhere:
        raise Unread(f"The last reader of `{area}` settled these in a file the book does not hold: {_some(nowhere)}. Have it look again.")
    if holes:
        found = "\n".join(f"- {hole}" for hole in holes)
        raise Unread(f"The last reader of `{area}` found these holes, and nobody compared the area again after it:\n\n{found}\n\nClose each one, then send a new reader.")
    out = tuple(f"{each}: {at.removeprefix(LEFT_OUT).strip()}" for each, at in last.settled.items() if at.startswith(LEFT_OUT))
    unexplained = [each.split(":", 1)[0] for each in out if len(each.split(":", 1)[1].split()) < 3]
    if unexplained:
        raise Unread(f"The last reader of `{area}` gives no reason why the book leaves these out: {_some(unexplained)}.")
    return AreaRead(area=area, listed=len(ids), exact_at_first=sum(each in first.settled for each in ids), readers=len(files), left_out=out)


def _nothing_in_dry_run(_logger: logging.Logger, *_args: object) -> str:
    return ""


@blueprint.node(stub=_nothing_in_dry_run)
def read_unrun(logger: logging.Logger, records: Path, play: Path) -> str:
    """Say what the owner owes on the code no step of the play ran, which is an area of its own. Nothing when the stack counts no lines."""
    left = [file for file in play.glob("*-not-run.txt") if file.read_text(encoding="utf-8").strip()]
    if not left or (records / BEHAVIOURS / f"{UNRUN}.json").is_file():
        return ""
    logger.info("the play left code nothing ran in %s", left[0])
    return (
        f"The play is green, and no step ran the lines of the app in `{left[0]}`. Nobody has said what they do. "
        f"Have the area `{UNRUN}` listed, with those lines as its files, and then read as any other."
    )


@blueprint.node(stub=_read_in_dry_run)
def read_audits(logger: logging.Logger, records: Path, app: Path, book: Path, whole: bool) -> Audits:
    """Say how each area was read and what the owner owes: a list of its behaviours, a reader, findings that settle each one, or a new reader after holes. A `whole` book also owes the area every entry shares, and a list of each file it names."""
    folder = records / BEHAVIOURS
    try:
        lists = _lists(folder)
    except Unread as said:
        return Audits(owed=str(said))
    if not lists:
        return Audits(owed=f"No reader has listed what the app does: `{folder}/` holds no list.")
    owed = [_unlisted(lists, book, folder)] if whole else []
    areas: list[AreaRead] = []
    for area, listed in lists.items():
        try:
            areas.append(_area(area, listed, records / AUDITS / area, app, book))
        except Unread as said:
            owed.append(str(said))
    logger.info("%d of %d areas are settled", len(areas), len(lists))
    return Audits(areas=tuple(areas), owed="\n\n".join(each for each in owed if each))
