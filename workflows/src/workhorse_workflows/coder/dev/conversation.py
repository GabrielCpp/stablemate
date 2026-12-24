"""The story's backbone conversation: the one session its builder's turns share, and the brief it was given."""
from __future__ import annotations

from pathlib import Path


def story_chain(slug: str) -> str:
    """The chain name the builder's turns on a story share."""
    return f"story:{slug}"


def brief_path(run_folder: Path, work_id: str) -> Path:
    """Where the brief of work item `work_id` is kept for every later turn."""
    return run_folder / "briefs" / f"{work_id.replace('/', '__')}.md"


def _session_path(brief: Path) -> Path:
    return brief.with_suffix(".session")


def holds_brief(brief: Path, session: str) -> bool:
    """Whether conversation `session` is the one that was given this brief."""
    ledger = _session_path(brief)
    return bool(session) and brief.is_file() and ledger.is_file() and ledger.read_text(encoding="utf-8") == session


def record_brief(brief: Path, session: str) -> None:
    """Note that conversation `session` was given this brief."""
    brief.parent.mkdir(parents=True, exist_ok=True)
    _session_path(brief).write_text(session, encoding="utf-8")


__all__ = ["brief_path", "holds_brief", "record_brief", "story_chain"]
