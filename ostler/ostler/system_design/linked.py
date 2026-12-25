"""The system design pages a milestone links, each with the code paths its contract places."""

from __future__ import annotations

from pathlib import Path

from ostler import markdown, milestone_areas
from ostler.system_design import contract, skills

DESIGN_FOLDER = "systems"


def pages(milestone: Path) -> list[Path]:
    """The design pages and manuals *milestone* links, from its own page or one of its area and journey pages."""
    found: list[Path] = []
    for page in milestone_areas.contract_pages(milestone.parent):
        for href in markdown.extract_refs(page.read_text(encoding="utf-8")).doc_hrefs:
            target = (page.parent / href.split("#", 1)[0]).resolve()
            if target.suffix == ".md" and DESIGN_FOLDER in target.parts and target.is_file() and target not in found:
                found.append(target)
    return found


def linked_pages(milestone: Path, repo: Path | None) -> list[dict]:
    """One row per design page *milestone* links, from its own page or one of its area and journey pages: its path, its title and the code paths the CLI places for it."""
    roots = skills.roots(repo, Path.home())
    rows: list[dict] = []
    for page in pages(milestone):
        found = contract.build(page, roots, repo)
        code = found.get("code")
        rows.append({
            "page": str(page),
            "title": found.get("title", ""),
            "paths": list(code["paths"]) if isinstance(code, dict) else [],
        })
    return rows
