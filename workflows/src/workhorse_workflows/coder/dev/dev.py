"""One builder takes a work item to code, tests and a book on one conversation."""
from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar, Literal

from ostler import markdown as ostler_markdown
from ostler.system_design import contract as sd_contract, skills as sd_skills
from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, NodeNotRunError, Workflow, WorkflowFailed, dry_run

from workhorse_workflows.coder.qa.conflicts import tell_conflicts
from workhorse_workflows.coder.qa.apps import match_booked, module_name, service_package
from workhorse_workflows.coder.qa.nodes import book_check, covered_services
from workhorse_workflows.coder.qa.reports import gate
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.dev.gates import failures, marked_finished, record_gates_passed
from workhorse_workflows.coder.dev.report import plan_arg, report_text, unbooked_message
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.run_branch.branch import resolve_trunk
from workhorse_workflows.coder.dev.conversation import (
    brief_path,
    holds_brief,
    record_brief,
    story_chain,
)
from workhorse_workflows.coder.role.turn_limit import (
    CUT_CONTINUE_NOTE,
    SILENCE_S,
    TURN_MINUTES,
    cut_notes,
    owner_profile,
    turn_seconds,
)
from workhorse_workflows.coder.dev.plan import record_plan, resolve_impl_context
from workhorse_workflows.coder.resolve.resolution import product_dir
from workhorse_workflows.coder.dev.result import BuildResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.dev.service_check import declared_services
from workhorse_workflows.coder.qa.stack import ensure_stack, release_copy, stack_builds
from workhorse_workflows.coder.work_item.story import (
    guard_story_file,
    prepare_story,
    resolve_workspace_dirs,
    workspace_dirs,
)
from workhorse_workflows.coder.run_branch.story_commit import (
    commit_leftovers,
    commit_plan_record,
)
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, epic_of, labels_of, story_of
from workhorse_workflows.kit import (
    current_branch,
    book_args,
    find_repo_root,
)



MECHANICAL_PREFIXES = (
    "Gate: ",
    "Stack build: ",
    "Check: ostler book check ",
    "Check: ostler book missing ",
    "Check: ostler book affected ",
    "Check: ostler book verified",
    "Check: the book commit",
)


def _is_mechanical(work: Work) -> bool:
    return (
        bool(work.problems)
        and not work.note
        and all(problem.startswith(MECHANICAL_PREFIXES) for problem in work.problems)
    )


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Dev(Workflow):
    """Dev one work item: one builder writes the simplest code that holds its cases, and the run commits it."""

    ENGINE_WORKTREE: ClassVar[bool] = False

    work: Work
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    target_env: Literal["local", "dev"] = "local"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack, release_copy})

    def setup(self) -> StoryPaths:
        """Resolve the item's story to paths and the workspace to directories."""
        self.call(resolve_workspace_dirs)
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        self.call(guard_story_file, story)
        self._refuse_unbooked(story)
        return story

    def _refuse_unbooked(self, story: StoryPaths) -> None:
        """Fail on services or places the story leaves out, and on a service no book covers. It runs in `setup`, so nothing of the refused story is saved and a resume reads the corrected file."""
        covered = self.call(
            covered_services, list(story.story_services), story_slug=story.story_slug, story_id=story.story_id
        ).services
        unbooked = [name for name in dict.fromkeys(story.story_services) if not match_booked(covered, [name])]
        if unbooked:
            raise WorkflowFailed(unbooked_message(unbooked, str(book_args(self.repo_dir)["service_books"])))
        if unsaid := [fault for fault in (story.services_unsaid, *story.delivery_faults) if fault]:
            raise WorkflowFailed(f"{story.story_path}: {'; '.join(unsaid)}. Then run the story again.")

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return labels_of(self.work.item)

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _branch(self) -> str:
        """The branch the run works on in this checkout, or nothing while the checkout sits on trunk."""
        root = find_repo_root(self.repo_dir)
        branch = current_branch(root)
        return "" if branch == resolve_trunk(root) else branch

    def _story_args(self, work: Work) -> dict[str, Any]:
        covered = self.call(
            covered_services, list(self.ctx.story_services),
            story_slug=self.ctx.story_slug, story_id=self.ctx.story_id,
        ).services
        return {
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self.ctx.story_epic or epic_of(work.item),
            "story_path": self.ctx.story_path,
            "story_services": self.ctx.story_services,
            "delivers": self.ctx.delivers,
            "planned_elsewhere": self.ctx.planned_elsewhere,
            "spec_dir": self.ctx.spec_dir,
            "branch": self._branch,
            "book_services": list(covered),
            "product_dir": str(product_dir(self.repo_dir)),
            **book_args(self.repo_dir),
        }

    def start(self) -> Continue:
        """Record what was already dirty, then build with whatever is red in hand."""
        self.call(snapshot_worktree_state)
        return Continue(None, self.build, work=self.work).because("the starting tree is on record")

    def _design_contract(self) -> str:
        """Render the `## Shape` claims and skill sections of any system design pages linked by this story."""
        story_file = Path(self.ctx.story_path)
        if not story_file.is_file():
            return ""
        repo = find_repo_root(self.repo_dir)
        skill_roots = sd_skills.roots(repo, Path.home())
        pages: list[Path] = []
        for href in ostler_markdown.extract_refs(story_file.read_text(encoding="utf-8")).doc_hrefs:
            target = (story_file.parent / href.split("#", 1)[0]).resolve()
            if target.suffix == ".md" and "systems" in target.parts and target.is_file() and target not in pages:
                pages.append(target)
        if not pages:
            return ""
        blocks: list[str] = []
        for page in pages:
            found = sd_contract.build(page, skill_roots, repo)
            lines = [f"### {found.get('title', page.stem)} (`{page.name}`)"]
            code = found.get("code")
            if isinstance(code, dict) and code.get("paths"):
                lines.append("- Placed paths: " + ", ".join(f"`{p}`" for p in code["paths"]))
            for claim in found.get("claims", []):
                lines.append(f"- **{claim['family']}**: {claim['text']}")
                for role_name, names in claim.get("fills", {}).items():
                    lines.append(f"  - {role_name}: {', '.join(names)}")
            for section in found.get("sections", []):
                lines.append(f"- Skill rule: `{section['skill']}` \"{section['heading']}\" (`{section['file']}:{section['line']}`)")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    def _turn(self, work: Work) -> BuildResult:
        """Send the full brief to a conversation that never had it, else only what is red now."""
        turn = role.turn(self, "dev-build", returns=BuildResult)
        chain = story_chain(self.ctx.story_slug)
        brief = brief_path(story_folder.launch_run_folder(self.run_dir), work.item.id)
        args = (
            turn.args
            | self._story_args(work)
            | {
                "brief_path": str(brief),
                "note": work.note,
                "report": "\n\n".join(work.problems),
                "advisor": self.has_delegate("advisor"),
                "services": self.call(declared_services).text,
                "design_contract": self._design_contract(),
            }
        )

        def write_brief(**changed: str) -> str:
            text = self.render_prompt(turn.prompt, args | changed)
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text(text, encoding="utf-8")
            return text

        new_session = not holds_brief(brief, self.chain_session(chain))
        mechanical = (not new_session) and _is_mechanical(work)
        if new_session:
            write_brief()
        elif work.note not in ("", CUT_CONTINUE_NOTE):
            write_brief(report="")
        seat: dict[str, Any] = {
            "returns": turn.returns,
            "power": "max" if new_session else "medium" if mechanical else "high",
            "timeout": self._turn_s,
            "deadline": self._turn_s,
            "silence": SILENCE_S,
            "profile": owner_profile("dev"),
            "add_dirs": workspace_dirs(self),
        }
        if not mechanical:
            seat["session"] = chain
            seat["rebrief"] = write_brief
        try:
            if new_session:
                return self.agent(turn.prompt, args=args, **seat)
            return self.agent(
                "dev/prompts/dev-follow-up.md",
                args={
                    "story_id": self.ctx.story_id,
                    "brief_path": str(brief),
                    "note": work.note,
                    "report": args["report"],
                    "result_schema": args["result_schema"],
                    "fresh_session": mechanical,
                },
                **seat,
            )
        finally:
            if not mechanical:
                record_brief(brief, self.chain_session(chain))

    def _cut(self, exc: AgentTimeout, work: Work, turn: str, state: str) -> Continue:
        """Continue a turn cut at its allowance once on its session, and ask the operator when the next one is cut too."""
        if exc.deadline_s is not None and work.note != CUT_CONTINUE_NOTE:
            self.logger.info("%s was cut at its allowance; continuing once on its session", turn)
            return Continue(None, getattr(self, state), work=work.told(CUT_CONTINUE_NOTE)).because("cut once: the same session goes on")
        return Continue(
            None,
            self.operator,
            question=cut_notes(turn, exc),
            state=state,
            value=work.told(""),
            mode="operator",
        ).because("cut twice: ask")

    @churn_detector(max=3)
    def build(self, work: Work) -> Continue | Done:
        """Run one builder turn that leaves the simplest code holding every case, record its plan and commit what it left. A plan, a stack or a status line the run cannot use goes back to the same session."""
        self.logger.info("building %s", work.item.id, extra={"activity": True})
        try:
            result = self._turn(work)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The build turn", "build")
        if result.status == "blocked":
            return self._ask(result.notes, "build", work)
        if result.conflicts:
            self.call(tell_conflicts, str(self.run_dir), self.ctx.story_slug, result.conflicts)
        errors = self._record_plan(result) if result.services or not self._planned() else []
        if errors:
            plan = "\n".join(["Gate: the plan's services", *(f"- {error}" for error in errors)])
            return Continue(result, self.build, work=work.told("").facing([plan])).because("the plan is invalid: follow-up")
        self._commit_rest()
        unusable = [f"Stack build: {problem}" for problem in self.call(stack_builds).problems]
        unusable += [report_text(failure) for failure in marked_finished(self, self.ctx)]
        gate_failures = failures(self, self.ctx)
        if gate_failures:
            unusable += [report_text(failure) for failure in gate_failures]
        else:
            record_gates_passed(self, self.ctx)
        covered = self.call(
            covered_services,
            list(self.ctx.story_services),
            story_slug=self.ctx.story_slug,
            story_id=self.ctx.story_id,
        ).services
        for service in covered:
            checked = self.call(book_check, service, story=self.ctx.story_id, story_slug=self.ctx.story_slug)
            if checked.exit_code:
                label = module_name(service_package(self.repo_dir, self.workspace, service), service)
                unusable.append(gate(f"ostler book check {label}", checked.output))
        if unusable:
            return Continue(result, self.build, work=work.told("").facing(unusable)).because("the next step cannot read it: follow-up")
        return Done(Outcome(status="passed")).because("built and committed")

    def _planned(self) -> bool:
        """Whether a plan that validated is on record, from this visit or an earlier one."""
        try:
            return self.output(record_plan).status == "valid"
        except NodeNotRunError:
            return (Path(self.ctx.spec_dir) / "plan-context.json").is_file()

    def _record_plan(self, result: BuildResult) -> list[str]:
        """Commit the plan the builder returned and resolve it to repositories, or answer what it names wrong."""
        recorded = self.call(
            record_plan, plan_arg(result), self.ctx.spec_dir, story_services=list(self.ctx.story_services)
        )
        if recorded.status == "invalid":
            return recorded.errors
        self.call(
            commit_plan_record,
            self.ctx.story_epic,
            self.ctx.story_slug,
            self.ctx.spec_dir,
            story_id=self.ctx.story_id,
        )
        self.call(resolve_impl_context, self.ctx.spec_dir, plan=recorded.document)
        return []

    def _commit_rest(self) -> None:
        """Commit what the build left uncommitted, because the plays and the checks read finished work only."""
        self.call(
            commit_leftovers,
            self.ctx.story_slug,
            self.ctx.spec_dir,
            list(self.output(snapshot_worktree_state).entries),
            story_id=self.ctx.story_id,
        )

    def _ask(self, question: str, state: str, work: Work) -> Continue:
        """Ask through the operator state, and come back to `state` with the answer."""
        return Continue(
            None,
            self.operator,
            question=question,
            state=state,
            value=work,
            mode=self.operator_mode,
        ).because("the builder is blocked: ask")

    def operator(
        self,
        question: str,
        state: str,
        value: Work,
        mode: Literal["auto", "human", "operator"] = "operator",
    ) -> Continue:
        """Ask through resolve, then enter the state the question came from again, with the answer as the work's note."""
        named = "\n".join([question, "", *value.problems]) if value.problems else question
        answer = self.handoff(Resolve, ask=value.told(named), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer)).because("answered: back to the builder")


__all__ = ["Dev"]
