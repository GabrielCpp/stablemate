"""Every failing check of a story: its status line, a copy it added, each repository check, and each service gate."""
from __future__ import annotations

from workhorse.pyflow import Workflow

from workhorse_workflows.coder.dev.copy import check_copies
from workhorse_workflows.coder.work_item.story_status import check_story_status
from workhorse_workflows.coder.dev.problem import from_findings, from_gate
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.dev.story_check import check_repositories
from workhorse_workflows.coder.dev.service import resolve_check_set
from workhorse_workflows.coder.role.result import GateFinding
from workhorse_workflows.coder.dev.value import FailureReport
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.dev.service_check import GATE_ORDER, run_gate


def marked_finished(flow: Workflow, story: StoryPaths) -> list[FailureReport]:
    """The builder's stamp on the story's Status line, which only the run may write."""
    stamped = flow.call(check_story_status, story.story_slug, epic=story.story_epic, story_path=story.story_path)
    if stamped.status != "dirty":
        return []
    finding = GateFinding(
        target=story.story_path,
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
    return [from_findings("story status", [finding], story.story_path)]


def failures(flow: Workflow, story: StoryPaths) -> list[FailureReport]:
    """Run every check of the story to its end, so one build turn hears of all that is red."""
    found: list[FailureReport] = []
    impl = flow.call(resolve_impl_context, story.spec_dir)
    roots = [entry.cwd for entry in impl.dispatch_list if entry.type != "docs"]
    copies = flow.call(
        check_copies,
        roots,
        story_slug=story.story_slug,
        story_id=story.story_id,
        spec_dir=story.spec_dir,
    )
    if copies.findings:
        found.append(from_findings("copies", copies.findings, copies.cwd))
    found += flow.call(
        check_repositories,
        roots,
        story_slug=story.story_slug,
        story_id=story.story_id,
    )
    checks = flow.call(
        resolve_check_set,
        tuple(impl.dispatch_list),
        story.story_slug,
        story.story_id,
    )
    for entry in checks.checks:
        for gate in GATE_ORDER:
            outcome = flow.call(
                run_gate, entry.cwd, entry.service, gate, service_type=entry.type
            )
            if outcome.status == "dirty":
                found.append(from_gate(outcome, entry.cwd))
    return found
