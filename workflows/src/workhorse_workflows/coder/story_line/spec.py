"""The spec pass's hand-over: which book paths it wrote, kept for the lanes after it."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.paths import SPEC_BOOK_PATHS_FILE
from workhorse_workflows.coder.shared.schemas.docs import SpecBookPaths


@blueprint.node
def record_spec_book_paths(
    logger: logging.Logger,
    book_paths: list[str] | None = None,
    spec_dir: str = "",
) -> SpecBookPaths:
    """Record the executable-book paths the spec pass wrote, so dev can read them back from the story's spec dir."""
    kept = list(dict.fromkeys(book_paths or []))
    if spec_dir:
        Path(spec_dir).mkdir(parents=True, exist_ok=True)
        (Path(spec_dir) / SPEC_BOOK_PATHS_FILE).write_text(json.dumps(kept, indent=2), encoding="utf-8")
    logger.info("the spec pass wrote %d book path(s)", len(kept))
    return SpecBookPaths(book_paths=kept)


__all__ = ["record_spec_book_paths"]
