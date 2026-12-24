"""Every failing check of a dev lap: the story's status line, a copy the story added, each repository check, and each service gate."""
from __future__ import annotations

from workhorse.pyflow import NodeNotRunError, Workflow

from workhorse_workflows.coder.dev.copy import check_copies
from workhorse_workflows.coder.work_item.story_status import check_story_status
from workhorse_workflows.coder.dev.problem import from_findings, from_gate
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.dev.story_check import check_repositories
from workhorse_workflows.coder.dev.service import resolve_check_set
from workhorse_workflows.coder.role.result import GateFinding
from workhorse_workflows.coder.dev.value import FailureReport
from workhorse_workflows.coder.dev.service_check import GATE_ORDER, run_gate


def failures(flow: Workflow, lap: int) -> list[FailureReport]:
    """Run every check of the lap to its end, so one build turn hears of all that is red."""
    found: list[FailureReport] = []
    stamped = flow.call(
        check_story_status,
        flow.ctx.story_slug,
        epic=flow.ctx.story_epic,
        story_path=flow.ctx.story_path,
    )
    try:
        impl = flow.output(resolve_impl_context)
    except NodeNotRunError:
        impl = flow.call(resolve_impl_context, flow.ctx.spec_dir)
    if stamped.status == "dirty":
        found.append(
            from_findings(
                "story status",
                [
                    GateFinding(
                        target=flow.ctx.story_path,
                        issue=(
                            f"the story's Status reads '{stamped.written}', which marks it "
                            "finished. The run reads that line to pick work, so the story "
                            "drops out of every later pass and out of QA."
                        ),
                        repair=(
                            "put the Status line back to the value it held before this "
                            "story's work. `git diff` on the story file shows it. Record "
                            "what you ran as prose under `## Implementation Status` instead. "
                            "The run stamps the outcome itself, from a QA run it performed."
                        ),
                    )
                ],
                flow.ctx.story_path,
                lap,
            )
        )
    roots = [entry.cwd for entry in impl.dispatch_list if entry.type != "docs"]
    copies = flow.call(
        check_copies,
        roots,
        story_slug=flow.ctx.story_slug,
        story_id=flow.ctx.story_id,
    )
    if copies.findings:
        found.append(from_findings("copies", copies.findings, copies.cwd, lap))
    found += flow.call(
        check_repositories,
        roots,
        story_slug=flow.ctx.story_slug,
        story_id=flow.ctx.story_id,
        lap=lap,
    )
    checks = flow.call(
        resolve_check_set,
        tuple(impl.dispatch_list),
        flow.ctx.story_slug,
        flow.ctx.story_id,
    )
    for entry in checks.checks:
        for gate in GATE_ORDER:
            outcome = flow.call(
                run_gate, entry.cwd, entry.service, gate, service_type=entry.type
            )
            if outcome.status == "dirty":
                found.append(from_gate(outcome, entry.cwd, lap))
    return found
