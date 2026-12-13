"""What the author's deterministic gates return under `--dry-run`."""
from __future__ import annotations

from workhorse_workflows.author.shared.schemas.main import NO_DESIGN_PAGES, Defects, DesignPages, VerifyReport


def clean(*_args: object, **_kwargs: object) -> Defects:
    """`validate_story`, `check_story_grounding`, `validate_coverage`, `validate_artifacts` — nothing wrong with what the run wrote."""
    return Defects(ok=True)


def holds(*_args: object, **_kwargs: object) -> VerifyReport:
    """`verify_reconcile`, `verify_integrity` — the graph reconciles and links up."""
    return VerifyReport(holds=True)


def no_design_pages(*_args: object, **_kwargs: object) -> DesignPages:
    """`load_design_pages` — a milestone that links no system design page."""
    return DesignPages(text=NO_DESIGN_PAGES)


__all__ = ["clean", "holds", "no_design_pages"]
