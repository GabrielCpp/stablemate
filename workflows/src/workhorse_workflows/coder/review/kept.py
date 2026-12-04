"""The kept set: past changes with a known defect, read from a TOML file."""
from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import Field, PositiveInt, ValidationError, model_validator
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.shared.schemas.review import ClosingFinding
from workhorse_workflows.kit.result import Result

PACKAGED = Path(__file__).parent / "kept-stablemate.toml"


class Known(Result):
    """One defect a change is known to carry: where it is and what is wrong."""

    path: str = Field(min_length=1)
    line: PositiveInt
    defect: str = Field(min_length=1)


class Change(Result):
    """One past change: the repository, the range it spans and the defects it carries."""

    name: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    base: str = Field(min_length=1)
    head: str = Field(min_length=1)
    known: tuple[Known, ...] = Field(min_length=1)
    repairs: tuple[ClosingFinding, ...] = Field(
        default=(),
        description="The findings an earlier reading confirmed and this change repairs, with the developer's answers, "
        "as the dev flow hands them to the reading of a repair.",
    )


class KeptSet(Result):
    """Every change a comparison reads."""

    changes: tuple[Change, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _names_are_unique(self) -> KeptSet:
        """A change is named once, so a row names one change."""
        names = [c.name for c in self.changes]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            raise ValueError(f"change names repeat: {', '.join(repeated)}")
        return self


def load_kept(path: Path, root: Path) -> KeptSet:
    """The kept set in `path`, each relative `repo` resolved against `root`. A file that cannot be read or does not validate fails the run."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise WorkflowFailed(f"the kept set {path} cannot be read: {exc}") from exc
    entries = data.get("change")
    if not isinstance(entries, list):
        raise WorkflowFailed(f"the kept set {path} holds no [[change]] entry")
    resolved = [
        {**entry, "repo": str((root / entry["repo"]).resolve())} if isinstance(entry, dict) and "repo" in entry else entry
        for entry in entries
    ]
    try:
        return KeptSet.model_validate({"changes": resolved})
    except ValidationError as exc:
        raise WorkflowFailed(f"the kept set {path} is not valid: {exc}") from exc


__all__ = ["PACKAGED", "Change", "KeptSet", "Known", "load_kept"]
