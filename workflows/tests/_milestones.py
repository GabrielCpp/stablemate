from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from _books import write_book
from workhorse._vendor.stablemate_core import books, config as core_config

BODY = """# Account access

## Outcome

Account holders lose their account with their password today.

- R1. An account holder signs in.
- R2. An account holder recovers access.

## Release Boundary

The milestone is complete when sign-in and recovery pass end to end.

## User Journeys

### Sign in

- services: account

An account holder signs in, then recovers access.

## Architecture Decisions

- **D1 (R1, R2).** Firebase owns authentication.

## Constraints

Existing account data remains readable.

## Acceptance

Sign-in and recovery pass end to end.

## Non-Goals

Profile editing is excluded.
"""


def milestone_folder(repo: Path, slug: str = "account-access") -> Path:
    """The folder of milestone *slug* for the code checkout *repo*, under its product in the artifacts folder."""
    home = books.milestones_home(repo)
    assert home is not None
    return home / slug


def milestone_key(repo: Path, slug: str = "account-access") -> str:
    """The `milestone.md` of *slug*, relative to the artifacts folder."""
    path = milestone_folder(repo, slug) / "milestone.md"
    return path.relative_to(core_config.resolve_artifacts_dir()).as_posix()


DESIGN_PAGE = """# Session

The time an account holder stays signed in.

## Contract

### `signin(email)`

Starts a session.

### `recover(email)`

Gives access back.
"""


def write_design_page(repo: Path) -> str:
    """Write one design page of the checkout *repo* and return its place's page, as a story names it."""
    path = books.systems_home(repo) / "account" / "session.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DESIGN_PAGE, encoding="utf-8")
    return path.relative_to(books.book_home(repo)).with_suffix("").as_posix()


def link_design_page(milestone_md: Path, repo: Path) -> str:
    """Write the design page, link it from the milestone and return its page as a story names it."""
    page = write_design_page(repo)
    target = os.path.relpath(books.book_home(repo) / f"{page}.md", milestone_md.parent)
    text = milestone_md.read_text(encoding="utf-8")
    milestone_md.write_text(text.replace("## Constraints\n", f"## Constraints\n\nIt holds the [session]({target}).\n", 1), encoding="utf-8")
    return page


def write_milestone(
    root: Path,
    slug: str = "account-access",
    *,
    status: str = "approved",
    epics: Sequence[str] = (),
    journeys: int = 1,
) -> Path:
    """Write a ready milestone folder of *journeys* user journeys for the checkout *root* and return its `milestone.md`."""
    path = milestone_folder(root, slug) / "milestone.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    listed = "epics: []\n" if not epics else "epics:\n" + "".join(f"- {e}\n" for e in epics)
    more = "".join(
        f"### Journey {n}\n\n- services: account\n\nAn account holder takes path {n}.\n\n"
        for n in range(2, journeys + 1)
    )
    body = BODY.replace("## Architecture Decisions", more + "## Architecture Decisions")
    path.write_text(
        f"---\ntype: milestone\ntitle: Account access\nstatus: {status}\n{listed}---\n{body}",
        encoding="utf-8",
    )
    write_book(root, "account")
    return path


def write_launch_milestone(repo: Path, *epics: str, status: str = "authored", name: str = "0001-launch", extra: str = "") -> Path:
    """A milestone that lists *epics*, whose id is `MS-` and its number."""
    path = milestone_folder(repo, name) / "milestone.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    listed = "".join(f"- {e}\n" for e in epics)
    path.write_text(
        f"---\nid: MS-{name[:4]}\ntype: milestone\ntitle: Launch\nstatus: {status}\nepics:\n{listed}{extra}---\n# Launch\n",
        encoding="utf-8",
    )
    return path
