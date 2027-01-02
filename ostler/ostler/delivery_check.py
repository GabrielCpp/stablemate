"""Target-folder and registered-material delivery verification helpers for `deliveries.py`."""

from __future__ import annotations

from pathlib import Path

from ostler import milestone_registry, milestone_target
from ostler.finding import Finding
from ostler.model import Graph, Milestone, Story
from ostler.servicebook.loading import BookError


def check_target_delivery(
    entry: str,
    folders: list[Path],
    units_cache: dict[Path, object],
    target_owners: dict[tuple[Path, str, str, int], Story],
    epic: str,
    story: Story,
    findings: list[Finding],
) -> None:
    """Validate one legacy `target/...` delivery claim and detect duplicate step ownership."""
    matched_folder: Path | None = None
    matched_steps: set[str] = set()
    first_err = ""
    for folder in folders:
        try:
            units = units_cache.get(folder)
            if units is None:
                units = milestone_target.extract_target_units(folder)
                units_cache[folder] = units
        except BookError as exc:
            first_err = first_err or str(exc)
            continue
        assert isinstance(units, milestone_target.TargetUnits)
        ms, _, _, _, _, errs = milestone_target.expand_target_entry(entry, units)
        if not errs:
            matched_folder, matched_steps = folder, ms
            break
        first_err = first_err or errs[0]
    if matched_folder is None:
        err_msg = (
            f"`delivers:` entry {first_err}"
            if first_err
            else f"`delivers:` entry `{entry}` names a target unit, and the story's milestone has no `target/` folder"
        )
        findings.append(
            Finding(
                "error",
                "unknown-delivery",
                f"story '{story.slug}' delivers a place that is not there: {err_msg}",
                epic,
                story.slug,
                path=story.path,
                line=1,
                suggestion="name an existing unit under `target/`",
            )
        )
        return
    _record_step_owners(matched_folder, matched_steps, target_owners, epic, story, findings)


def check_registered_delivery(
    graph: Graph,
    entry: str,
    milestones: list[Milestone],
    reg_cache: dict[Path, milestone_target.TargetUnits],
    target_owners: dict[tuple[Path, str, str, int], Story],
    epic: str,
    story: Story,
    findings: list[Finding],
) -> None:
    """Validate one canonical registered-material delivery claim and detect duplicate step ownership."""
    folder, msteps, err = milestone_registry.check_registered_delivery(graph, entry, milestones, reg_cache)
    if folder is None:
        findings.append(
            Finding(
                "error",
                "unknown-delivery",
                f"story '{story.slug}' delivers a place that is not there: {err}",
                epic,
                story.slug,
                path=story.path,
                line=1,
            )
        )
        return
    _record_step_owners(folder, msteps, target_owners, epic, story, findings)


def _record_step_owners(
    folder: Path,
    matched_steps: set[str],
    target_owners: dict[tuple[Path, str, str, int], Story],
    epic: str,
    story: Story,
    findings: list[Finding],
) -> None:
    for key in sorted(matched_steps):
        page_uc, num_s = key.rsplit(" step ", 1)
        page, code = page_uc.split("#", 1)
        step_num = int(num_s)
        other = target_owners.setdefault((folder, page, code, step_num), story)
        if other is not story:
            findings.append(
                Finding(
                    "error",
                    "step-delivered-twice",
                    f"stories '{other.slug}' and '{story.slug}' both deliver {page}#{code} step {step_num}",
                    epic,
                    story.slug,
                    path=story.path,
                    line=1,
                    suggestion="leave the step to one story",
                )
            )
            return
