"""What the review reads, what the agent reports, and what accounting finds."""
from __future__ import annotations

from pydantic import BaseModel
from workhorse.pyflow import dry_run


class CompleteRead(BaseModel):
    """Every parseable record of every status in every repository, the files that did not parse, and the milestones still to build."""

    ids: list[str] = []
    listing: list[str] = []
    shelf: str = ""
    unreadable: list[str] = []
    milestones: list[str] = []


class Cluster(BaseModel):
    """Two or more records that share one cause."""

    name: str
    cause: str
    ids: list[str]


class Singleton(BaseModel):
    """One record whose cause no other record shares."""

    id: str
    cause: str


@dry_run(
    clusters=[{"name": "dry-run", "cause": "dry run", "ids": ["dry-run-1", "dry-run-2", "dry-run-3"]}],
    singletons=[],
    summary="dry run",
)
class TrendReport(BaseModel):
    """The clusters in the order to fix them, the singletons and a paragraph for the maintainer."""

    clusters: list[Cluster]
    singletons: list[Singleton]
    summary: str


class Accounting(BaseModel):
    """Whether every id of the read appears in the report exactly once."""

    missing: list[str] = []
    duplicated: list[str] = []
    unknown: list[str] = []

    @property
    def ok(self) -> bool:
        return not (self.missing or self.duplicated or self.unknown)


@dry_run(path="trends.md", changed=True)
class TrendsWritten(BaseModel):
    """Where `trends.md` landed and whether this write changed its text."""

    path: str
    changed: bool
