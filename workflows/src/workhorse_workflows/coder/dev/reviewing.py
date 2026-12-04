"""The two steps the dev flow takes around the review flow: filing what it confirmed, and closing the repair."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from workhorse import worklist as wl

from workhorse_workflows.coder.review import ReviewClosing
from workhorse_workflows.coder.review.nodes import record_marks, record_review, stored_review
from workhorse_workflows.coder.shared import causes, work
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.review import ANSWERS_FILE, answer_sections
from workhorse_workflows.coder.shared.schemas.review import ClosingFinding, RepoRange, ReviewReport, SendBack
from workhorse_workflows.coder.shared.story_commit import commit_plan_record
from workhorse_workflows.kit import head_sha

if TYPE_CHECKING:
    from workhorse_workflows.coder.dev.flow import Dev


def file_review(
    flow: Dev, judge: causes.Judge, worklist: wl.WorkList, work_id: str, report: ReviewReport, number: int
) -> None:
    """File the confirmed and the unverified findings of one review round, and save the report beside the plan."""
    confirmed = [f.model_dump() for f in report.findings]
    unverified = [c.model_dump() | {"issue": f"Unverified: {c.issue}"} for c in report.unverified]
    filed = causes.file_findings(judge, worklist, work_id, "review", number, confirmed + unverified, by="review")
    if filed:
        flow.logger.info("the review filed %d finding(s) against %s", len(filed), work_id)
    ids = [it.id for it in work.finding_items(work_id, "review", number, confirmed)]
    flow.call(record_review, report, ids, flow.ctx.spec_dir)


def closing_failures(flow: Dev) -> list[str]:
    """Have the closing reading mark each confirmed finding not marked closed or declined yet, and name the ones it holds open."""
    held = stored_review(flow.ctx.spec_dir)
    if held is None:
        return []
    marked = {m.id for m in held.marks if m.outcome != "open"}
    path = Path(flow.ctx.spec_dir) / ANSWERS_FILE
    answers = answer_sections(path.read_text(encoding="utf-8") if path.is_file() else "")
    todo = [
        ClosingFinding(id=fid, target=v.target, issue=v.issue, repair=v.repair, answer=answers.get(fid, ""))
        for fid, v in zip(held.filed, held.report.confirmed, strict=False)
        if fid not in marked
    ]
    if not todo:
        return []
    ranges = tuple(
        RepoRange(path=r.path, base=r.head, head=head_sha(r.path), dirty=False) for r in held.report.reviewed
    )
    closing = flow.handoff(
        ReviewClosing,
        findings=tuple(todo),
        ranges=ranges,
    )
    flow.call(record_marks, closing.marks, flow.ctx.spec_dir)
    flow.call(
        commit_plan_record, flow.epic, flow.ctx.story_slug, flow.ctx.spec_dir, story_id=flow.ctx.story_id
    )
    still = [m for m in closing.marks if m.outcome == "open"]
    if not still:
        return []
    lines = "\n".join(f"- `{m.id}`: {m.evidence}" for m in still)
    return [f"The review's closing check holds these findings open:\n{lines}"]


def review_repair_key(work_id: str) -> str:
    """The name the reading of a work item's review repair is recorded under, apart from any QA send-back."""
    return "review-" + hashlib.sha256(work_id.encode()).hexdigest()[:12]


def review_repair_bases(spec_dir: str) -> dict[str, str]:
    """The head each repo held when the review read it, for each repo that moved since, and none when the review filed no finding."""
    held = stored_review(spec_dir)
    if held is None or not held.filed:
        return {}
    return {r.path: r.head for r in held.report.reviewed if head_sha(r.path) != r.head}


def review_repair_reading(flow: Dev, work_id: str, state_dir: str) -> tuple[str, dict[str, str]] | None:
    """The key and the bases of the review findings' repair while it is unread, none when the review filed nothing or nothing moved."""
    key = review_repair_key(work_id)
    if flow.call(send_back_state, state_dir, key).read:
        return None
    bases = review_repair_bases(flow.ctx.spec_dir)
    return (key, bases) if bases else None


def send_back_reading(flow: Dev, w: wl.WorkList, work_id: str, state_dir: str) -> tuple[str, dict[str, str]] | None:
    """The key and the bases of the QA send-back's repair while it is unread, none when QA sent nothing back."""
    key = send_back_key(w, work_id)
    held = flow.call(send_back_state, state_dir, key) if key else None
    return None if held is None or held.read or not held.bases else (key, held.bases)


def send_back_key(w: wl.WorkList, work_id: str) -> str:
    """A name for the QA send-back the work item is on, empty when QA filed nothing against it."""
    ids = sorted(it.id for it in work.findings_of(w, work_id) if it.payload.get("source") == "qa")
    return hashlib.sha256(",".join(ids).encode()).hexdigest()[:12] if ids else ""


def _send_back_file(state_dir: str, key: str) -> Path:
    return Path(state_dir) / "send-back" / f"{key}.json"


def _read_send_back(state_dir: str, key: str) -> SendBack:
    try:
        return SendBack.model_validate_json(_send_back_file(state_dir, key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return SendBack()


def _write_send_back(state_dir: str, key: str, held: SendBack) -> SendBack:
    path = _send_back_file(state_dir, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(held.model_dump_json(), encoding="utf-8")
    return held


@blueprint.node
def record_send_back(logger: logging.Logger, state_dir: str, key: str, paths: list[str]) -> SendBack:
    """Record each repo's head before a send-back's repair turn, keeping the heads an earlier visit of the same send-back recorded."""
    if _send_back_file(state_dir, key).is_file():
        return _read_send_back(state_dir, key)
    logger.info("recorded the heads of %d repo(s) before the repair of send-back %s", len(paths), key)
    return _write_send_back(state_dir, key, SendBack(bases={path: head_sha(path) for path in paths}))


@blueprint.node
def send_back_state(logger: logging.Logger, state_dir: str, key: str) -> SendBack:
    """The heads recorded for a send-back and whether its repair was read, empty when none was recorded."""
    return _read_send_back(state_dir, key)


@blueprint.node
def mark_send_back_read(logger: logging.Logger, state_dir: str, key: str) -> SendBack:
    """Record that a send-back's repair was read, so a resume or a later lap does not read it again."""
    held = _read_send_back(state_dir, key)
    return _write_send_back(state_dir, key, held.model_copy(update={"read": True}))
