"""The QA flow's models: the owner's verdict, and what each deterministic gate returns."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.role.result import CoderResult, Finding
from workhorse_workflows.kit.qa.schemas import QaPlanRun, QaResult, QaStatus, StackStatus


@dry_run(status="passed")
class QaPlanValidation(CoderResult):
    """`ostler qa validate` — is the authored `qa_plan.py` a plan the runner can execute?"""

    status: Literal["passed", "invalid"] = "invalid"
    notes: str = ""
    ostler: dict[str, Any] = {}


class QaCleared(CoderResult):
    """`clear-qa-evidence.py` — the stale `qa/` outputs and root verdict are gone."""

    cleared: bool = False


class StackTornDown(CoderResult):
    """`release_copy` — the run is over, so the stack copy it leased need not outlive it."""

    torn_down: Literal["yes", "no", "skipped"] = "no"
    notes: str = ""


class StackTarget(CoderResult):
    """`stack_target`: which book's stack this run brings up, and the copy it holds there."""

    near: str = ""
    lease: str = ""
    env: dict[str, str] = Field(default_factory=dict)


class StackBuilds(CoderResult):
    """`stack_builds`: the services whose `build` names a path the code checkout lacks, one line each."""

    problems: list[str] = Field(default_factory=list)


class ScreenshotFlush(CoderResult):
    """`flush-root-screenshots.py` — stray root images relocated into `<spec_dir>/qa/`."""

    flushed: int = 0
    kept_tracked: int = 0
    notes: str = ""


class RegressionSuite(CoderResult):
    """One service's declared regression command, resolved to where it runs."""

    label: str = ""
    cwd: str = ""
    command: str = ""


class RegressionSuites(CoderResult):
    """`detect_regression_suites` — which committed suites, if any, this plan put at risk."""

    suites: list[RegressionSuite] = []


class RegressionRun(CoderResult):
    """`run_regression_suite` — the committed journey suites' own verdict."""

    status: Literal["passed", "failed", "blocked", "skipped", "error"] = "skipped"
    failing_tests: list[str] = []
    log_path: str = ""
    notes: str = ""

    def as_qa_result(self) -> QaResult:
        """The story's running verdict, in the four states everything downstream routes on."""
        mirrored: QaStatus = "passed" if self.status == "skipped" else (
            "blocked" if self.status == "error" else self.status
        )
        notes = (
            f"regression {self.status}: {self.notes}"
            if self.status in {"skipped", "error"}
            else self.notes
        )
        return QaResult(status=mirrored, notes=notes)


class QaFinding(Finding):
    """One product defect the QA owner proved and hands back for the story's dev owner to fix."""

    id: str = Field(
        default="",
        description="Any stable handle. Reuse the same one when you restate a finding "
        "across passes.",
    )


@dry_run(status="passed")
class QaOwnerResult(CoderResult):
    """`scenario_qa/prompts/qa-story.md`: the QA owner's verdict on its story."""

    status: Literal["passed", "findings", "blocked"] = Field(
        description="`passed` when the scored run of `qa_plan.py` passed and every obligation "
        "is covered. `findings` when "
        "the scored run failed on the product and each failure is one entry in `findings`. "
        "`blocked` only when something an operator alone can decide stops you: a credential, "
        "a deployed environment, hardware, or a product call neither the story nor the book "
        "settles. A plan, stack or setup problem is yours to repair and is never `blocked`.",
    )
    notes: str = Field(
        default="",
        description="What you planned, repaired and ran, and the scored run's result. On "
        "`blocked`, the one question that would unblock you and what you ruled out first.",
    )
    findings: list[QaFinding] = Field(
        default=[],
        description="On `findings`, one entry per product defect the scored run proved, each "
        "with the scenario and assertion that failed and the smallest product change that "
        "would pass it. Empty on `passed` and on `blocked`.",
    )
    live: list[str] = Field(
        default=[],
        description="Each criterion only a person working the target environment can show, as "
        "`ac:<n>: <what the runbook proves>`. Its proof is `manual-qa.md` in the spec dir, in "
        "the plan-qa form, and the checks refuse the turn when that runbook is missing or off it.",
    )


__all__ = [
    "QaCleared",
    "QaFinding",
    "QaOwnerResult",
    "QaPlanRun",
    "QaPlanValidation",
    "QaResult",
    "QaStatus",
    "RegressionRun",
    "RegressionSuite",
    "RegressionSuites",
    "ScreenshotFlush",
    "StackStatus",
    "StackTarget",
    "StackTornDown",
]
