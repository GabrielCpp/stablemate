"""The system design pages a milestone links, and the code paths each one places."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler.system_design import linked
from workhorse_workflows.author.shared.nodes import stubs as _stubs
from workhorse_workflows.author.shared.nodes.blueprint import blueprint
from workhorse_workflows.author.shared.paths import agents_repo_root
from workhorse_workflows.author.shared.schemas.main import NO_DESIGN_PAGES, DesignPages


def placed_pages(milestone_dir: str, repo_dir: str = "") -> list[dict]:
    """The pages the milestone in *milestone_dir* links, each with its placed paths; none without a milestone."""
    milestone = Path(milestone_dir.strip()) / "milestone.md" if milestone_dir.strip() else None
    if milestone is None or not milestone.is_file():
        return []
    return linked.linked_pages(milestone, agents_repo_root(repo_dir))


def _line(row: dict) -> str:
    head = f"- `{row['page']}` ({row['title']}): "
    if not row["paths"]:
        return head + "places no code"
    return head + ", ".join(f"`{path}`" for path in row["paths"])


@blueprint.node(stub=_stubs.no_design_pages)
def load_design_pages(logger: logging.Logger, milestone_dir: str = "", repo_dir: str = "") -> DesignPages:
    """The linked design pages as a markdown list for the story writer, and every path they place."""
    rows = placed_pages(milestone_dir, repo_dir)
    logger.info("milestone links %d system design page(s)", len(rows))
    if not rows:
        return DesignPages(text=NO_DESIGN_PAGES)
    paths = list(dict.fromkeys(path for row in rows for path in row["paths"]))
    return DesignPages(text="\n".join(_line(row) for row in rows), paths=paths)


__all__ = ["load_design_pages", "placed_pages"]
