"""The answer check of a dev lint: which handed defects the owner's answers settle, and what is still open."""
from __future__ import annotations

from typing import TYPE_CHECKING

from workhorse_workflows.coder.dev.report import rejected_text
from workhorse_workflows.coder.dev.result_check import resolve_review_context, settle_findings

if TYPE_CHECKING:
    from workhorse_workflows.coder.dev.dev import Dev


def settle_failures(flow: Dev, ids: list[str]) -> list[str]:
    """Check the answer to each handed defect, and name what has no answer or an answer that does not hold."""
    if not ids:
        return []
    context = flow.call(resolve_review_context, flow.ctx.spec_dir, workspace=flow.workspace, branch=flow._branch)
    verdict = flow.call(
        settle_findings,
        flow.ctx.story_slug,
        flow.ctx.story_id,
        filed=ids,
        repos=context.affected_repo_paths,
    )
    if not (verdict.open or verdict.errors):
        return []
    reasons = rejected_text(verdict.rejected, verdict.errors)
    unanswered = [fid for fid in verdict.open if fid not in verdict.rejected]
    lines = [f"Answers: {len(verdict.open)} defect(s) are still open."]
    if unanswered:
        lines.append("No answer settles " + ", ".join(f"`{fid}`" for fid in unanswered) + ".")
    if reasons:
        lines.append(reasons)
    return ["\n".join(lines)]
