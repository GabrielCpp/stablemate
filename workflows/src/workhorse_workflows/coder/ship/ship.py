"""One owner gets each repo's pull request green, and the run never merges it."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, dry_run
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.ship.ci import poll_pr_checks, push_ci_fix
from workhorse_workflows.coder.role.turn_limit import (
    SILENCE_S,
    TURN_MINUTES,
    cut_notes,
    owner_profile,
    turn_seconds,
)
from workhorse_workflows.coder.ship.value import CiChecks, ShipOutcome
from workhorse_workflows.coder.work_item.value import WorkspaceDirs
from workhorse_workflows.coder.work_item.story import resolve_workspace_dirs
from workhorse_workflows.coder.ship.branch import open_run_prs


@dry_run(branch="dry-run-branch")
class Ship(Workflow):
    """Open the run branch's pull requests, read their CI, and hand each red repo to one fixing turn."""

    branch: str
    base_branch: str = ""
    proof: str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    def setup(self) -> WorkspaceDirs:
        return self.call(resolve_workspace_dirs)

    def start(self) -> Continue | Done:
        prs = self.call(open_run_prs, branch=self.branch, base_branch=self.base_branch, proof=self.proof)
        if prs.failures:
            question = (
                f"Could not push or open pull request(s) for {self.branch}: "
                + "; ".join(prs.failures)
            )
            return Continue(prs, self.operator, question=question, state="start", value=CiChecks())
        if not prs.pr_urls:
            return Done(prs)
        return Continue(prs, self.poll)

    def poll(self, asked: bool = False) -> Continue | Done:
        prs = self.output(open_run_prs)
        unread: list[str] = []
        without_ci: list[str] = []
        for repo_dir in prs.repo_dirs:
            checks = self.call(poll_pr_checks, repo_dir, self.branch).model_copy(update={"repo_dir": repo_dir})
            if checks.status == "blocked":
                return Continue(
                    checks,
                    self.operator,
                    question=f"the CI token cannot read checks on {Path(repo_dir).name}: {checks.summary}",
                    state="poll",
                    value=checks,
                )
            if checks.status == "failed":
                return Continue(checks, self.fix, red=checks)
            if checks.status == "unavailable":
                unread.append(f"{Path(repo_dir).name}: {checks.summary}")
            if checks.status == "none":
                without_ci.append(Path(repo_dir).name)
        if unread and not asked:
            question = (
                f"CI gave no reading on {'; '.join(unread)}. Start its checks, then answer and they are read again. "
                "When they still give no reading, the run ends and says the branch is not green."
            )
            return Continue(prs, self.operator, question=question, state="poll", value=CiChecks(status="unavailable"))
        if unread:
            self.logger.warning("%s is not green, CI gave no reading on %s", self.branch, "; ".join(unread))
            return Done(prs)
        if without_ci:
            self.logger.info("%s has no CI to read on %s", self.branch, ", ".join(without_ci))
            return Done(prs)
        return Done(prs.model_copy(update={"green": True}))

    @churn_detector(max=3, key=lambda red: red.repo_dir)
    def fix(self, red: CiChecks) -> Continue:
        repo = Path(red.repo_dir).name
        self.logger.info("fixing the CI of %s in %s", self.branch, repo, extra={"activity": True})
        turn = role.turn(self, "ship", returns=ShipOutcome)
        try:
            result: ShipOutcome = self.agent(
                turn.prompt,
                returns=turn.returns,
                power="medium",
                timeout=turn_seconds(self.turn_minutes),
                deadline=turn_seconds(self.turn_minutes),
                silence=SILENCE_S,
                profile=owner_profile("ci"),
                session=f"ship:{self.branch}:{repo}",
                cwd=red.repo_dir,
                add_dirs=list(self.ctx.dirs),
                args=turn.args
                | {"ci_branch": self.branch, "report": red.summary, "operator_context": red.note},
            )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The CI owner turn", exc), state="fix", value=red)
        if result.blocked:
            return Continue(result, self.operator, question=result.notes, state="fix", value=red)
        pushed = self.call(push_ci_fix, red.repo_dir, self.branch)
        if pushed.status != "pushed":
            question = f"Could not push the fix for {self.branch} in {repo}: {pushed.notes}"
            return Continue(pushed, self.operator, question=question, state="fix", value=red)
        return Continue(pushed, self.poll)

    def operator(self, question: str, state: str, value: CiChecks) -> Continue:
        answer = self.handoff(Resolve, ask=question)
        if state == "start":
            return Continue(None, self.start)
        if state == "poll":
            return Continue(None, self.poll, asked=value.status == "unavailable")
        return Continue(None, self.fix, red=value.model_copy(update={"note": answer}))


__all__ = ["Ship"]
