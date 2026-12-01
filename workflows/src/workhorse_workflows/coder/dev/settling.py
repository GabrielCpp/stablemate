"""The answer check of a dev lap: which filed findings the owner's answers settle, and what is still open."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from workhorse import worklist as wl

from workhorse_workflows.coder.dev.report import rejected_text, unconsulted_text
from workhorse_workflows.coder.shared import work
from workhorse_workflows.coder.shared import causes
from workhorse_workflows.coder.shared.counsel import consulted
from workhorse_workflows.coder.shared.judge import Judge
from workhorse_workflows.coder.shared.review import resolve_review_context, settle_findings
from workhorse_workflows.coder.shared.schemas.dev_story import FollowUp

if TYPE_CHECKING:
    from workhorse_workflows.coder.dev.flow import Dev


def settle_failures(flow: Dev, w: wl.WorkList, work_id: str, state_dir: Path) -> list[str]:
    """Settle each open finding of the work item by its answer, and name what stays open or lacks the advisor's word."""
    items = work.open_findings(w, work_id)
    ids = [it.id for it in items]
    if not ids:
        return []
    context = flow.call(
        resolve_review_context,
        flow.ctx.spec_dir,
        workspace=flow.workspace,
        branch=flow.branch,
    )
    verdict = flow.call(
        settle_findings,
        flow.ctx.story_slug,
        flow.ctx.story_id,
        filed=ids,
        repos=context.affected_repo_paths,
        reuse=[it.id for it in items if it.payload.get("category") == "Reuse"],
    )
    work.move(w, verdict.settled, work.SETTLED, kind=work.FINDING, by="settlement")
    work.move(w, verdict.declined, work.DECLINED, kind=work.FINDING, by="settlement")
    work.move(w, verdict.open, work.OPEN, kind=work.FINDING, by="settlement")
    failures: list[str] = []
    if verdict.open or verdict.errors:
        reasons = rejected_text(verdict.rejected, verdict.errors)
        unanswered = [fid for fid in verdict.open if fid not in verdict.rejected]
        lines = [f"Answers: {len(verdict.open)} finding(s) are still open."]
        if unanswered:
            lines.append("No answer settles " + ", ".join(f"`{fid}`" for fid in unanswered) + ".")
        if reasons:
            lines.append(reasons)
        failures.append("\n".join(lines))
    if flow.has_delegate("advisor"):
        heard = consulted(state_dir, work_id)
        unconsulted = [fid for fid in verdict.declined if fid not in heard]
        if unconsulted:
            work.move(w, unconsulted, work.OPEN, kind=work.FINDING, by="settlement")
            failures.append(unconsulted_text(unconsulted))
    return failures


def _reports(entries: list[FollowUp]) -> dict[str, str]:
    """Each follow-up entry by its index, as its title and the reason it gave."""
    return {
        str(i): f"{e.title}: {e.reason}" if e.reason else e.title
        for i, e in enumerate(entries)
    }


def product_work(judge: Judge, logger: logging.Logger, entries: list[FollowUp]) -> list[FollowUp]:
    """The entries the judge reads as product work or as a pre-existing defect, the latter filed with that pattern; each other one is logged for the operator with what it is instead."""
    reports = _reports(entries)
    outside = causes.not_product(judge, reports)
    kept: list[FollowUp] = []
    for i, entry in enumerate(entries):
        kind = outside.get(str(i))
        if kind is None:
            kept.append(entry)
        elif kind == causes.PRE_EXISTING:
            kept.append(entry.model_copy(update={"pattern": causes.PRE_EXISTING}))
        else:
            logger.info("[%s] %r is no product work, so it is not filed", kind, reports[str(i)])
    return kept
