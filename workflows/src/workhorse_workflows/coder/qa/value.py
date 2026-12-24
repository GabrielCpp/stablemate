"""The book lane's models: the seat's verdict, and what each play of the book returns."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.role.result import CoderResult, Finding
from workhorse_workflows.kit.qa.schemas import StackStatus
from workhorse_workflows.kit.result import Result


class QaFinding(Finding):
    """One product defect the QA owner proved and hands back for the story's dev owner to fix."""

    id: str = Field(
        default="",
        description="Any stable handle. Reuse the same one when you restate a finding "
        "across passes.",
    )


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


class ServiceCalls(Result):
    """The calls of one service the story's claims bear on."""

    service: str = Field(description="The service's name, as the folder under `services/` spells it.")
    calls: list[str] = Field(
        default=[],
        description="The calls of that service the story's claims bear on, by the name the book "
        "gives them.",
    )


@dry_run(status="passed")
class QaOwnerResult(CoderResult):
    """`qa/prompts/qa-book.md`: the book seat's verdict on its story."""

    status: Literal["passed", "findings", "blocked"] = Field(
        description="`passed` when every claim a call can show is stated by the book and the "
        "targeted run of the touched calls exits 0 with nothing for the developer to fix. "
        "`findings` when the app does not do what a claim says, and each such claim is one entry "
        "in `findings`. `blocked` only when the base run was red or the environment was not "
        "healthy: repair nothing there and say what you saw.",
    )
    notes: str = Field(
        default="",
        description="What you played and edited, and the claims no call can show with the reason "
        "for each. On `blocked`, the output that stopped you.",
    )
    findings: list[QaFinding] = Field(
        default=[],
        description="On `findings`, one entry per claim of the story the app does not meet: the "
        "claim in the story's words, the call, and the answer the app gave. Empty otherwise.",
    )
    calls: list[ServiceCalls] = Field(
        default=[],
        description="The calls you played, per covered service. The workflow selects what it plays "
        "from the story's diff, so this list is informative only.",
    )
    unreached: list[str] = Field(
        default=[],
        description="The story's claims you could not state in the book, one per entry, in the "
        "story's words, for example `no request reaches the report service`. A claim you stated "
        "and played is not listed. Empty when the book states every claim.",
    )


class BookPaths(CoderResult):
    """`changed_book_paths`: the paths the story changed under the covered services' book folders."""

    paths: list[str] = []


class CoveredServices(CoderResult):
    """`covered_services`: the story's services that have an executable book."""

    services: list[str] = []


class BookPlay(CoderResult):
    """One run of the book tool: its exit code, the tail of its output and the journeys that outlived their own limit."""

    exit_code: int = 0
    output: str = ""
    timeouts: list[str] = []


class BaseRed(Result):
    """One play of the book as it stood at story start that the story's app failed."""

    service: str = ""
    journey: str = ""
    report: str = ""


class BasePlay(CoderResult):
    """`play_base`: the story's selection played on the books as they stood at story start, against the story's app, before the seat edits them."""

    played: bool = False
    reds: list[BaseRed] = []
    unjudged: list[str] = []
    stopped: list[str] = []


class BookDecisions(CoderResult):
    """`book_decisions`: the cells of the decisions a service's change touched, and the inputs of the screens it touched that no condition reads."""

    service: str = ""
    played: list[str] = []
    unreached: list[str] = []
    gaps: list[str] = []
    cells: dict[str, str] = {}


class FlagDifferences(CoderResult):
    """`read_flag_differences`: the flag differences the plays of the cells declared."""

    differences: list[FlagDifference] = []


class BookScope(CoderResult):
    """`book_scope`: whether a play of one service's book is the whole book, the changed paths that decided it, and the journeys this pass wrote or edited."""

    whole: bool = False
    shared: list[str] = []
    changed: int = 0
    journeys: list[str] = []


ReviewVerdictKind = Literal["played", "tested", "recorded", "checked", "unobserved", "unmet"]


class ReviewVerdict(Result):
    """One acceptance criterion as the end review judged it."""

    criterion: int = Field(description="The criterion's number in the list the prompt gives, from 1.")
    verdict: ReviewVerdictKind = Field(
        description="`unmet` when evidence shows the criterion fails. `played` when a step of a play observes it. "
        "`tested` when a test of the repository covers it. `recorded` when earlier evidence in the spec dir shows it. "
        "`checked` when you observed it yourself with one bounded check. `unobserved` when nothing shows it and no "
        "bounded check can.",
    )
    evidence: str = Field(
        default="",
        description="What shows the verdict: the journey or call, the test and its result, the file with its date and "
        "commit, the command and its result, or what fails.",
    )
    target: str = Field(
        default="",
        description="On `unmet`, where the defect lives as `repo/path:line`, or the story's path when the criterion "
        "names something that does not exist.",
    )


BaseVerdictKind = Literal["claimed", "book", "repaired", "regression"]


class BaseVerdict(Result):
    """One red play of the book as it stood at story start, as the end review judged it."""

    red: int = Field(description="The red play's number in the list the prompt gives, from 1.")
    verdict: BaseVerdictKind = Field(
        description="`claimed` when an acceptance criterion of the story changes the behaviour the red step held. "
        "`book` when the step failed on its own setup and a green step of the edited book shows the same user doing "
        "the same thing with the same result. `repaired` when the same step, with the same actor, input and expected "
        "answer, passes in this pass's plays. `regression` otherwise.",
    )
    evidence: str = Field(
        default="",
        description="The criterion quoted, the green step named, or on `regression` the user who loses what, the call "
        "and the answer the app gives now.",
    )
    target: str = Field(default="", description="On `regression`, where the defect lives as `repo/path:line`.")


FlagVerdictKind = Literal["claimed", "harm"]


class FlagDifference(Result):
    """One cell the app showed or answered differently with a flag off and on, which the book declares."""

    service: str = ""
    line: str = ""
    report: str = ""


class FlagVerdict(Result):
    """One declared flag difference as the end review judged it."""

    difference: int = Field(description="The flag difference's number in the list the prompt gives, from 1.")
    verdict: FlagVerdictKind = Field(
        description="`claimed` when an acceptance criterion of the story, or a decision or page of the books, says "
        "the flag should change this for the person. `harm` otherwise: the flag takes data, a warning or a choice "
        "from the person and nothing says it should.",
    )
    evidence: str = Field(
        default="",
        description="The criterion, decision or page quoted, or on `harm` the person, what they lose and the cell.",
    )
    target: str = Field(default="", description="On `harm`, where the defect lives as `repo/path:line`.")


class RuleConflict(Result):
    """Two approved levels of the product's rules that contradict each other on one criterion. The operator settles it."""

    criterion: int = Field(description="The criterion's number in the list the prompt gives, from 1.")
    higher: str = Field(description="The rule of the higher level: its page or story, then its words, quoted.")
    lower: str = Field(description="The rule of the lower level: its page, decision or story, then its words, quoted.")
    app: str = Field(description="What a person meets in the app now, and which of the two rules that follows.")


@dry_run(verdicts=[])
class QaReviewResult(CoderResult):
    """`qa/prompts/qa-review.md`: the end review's verdict on each acceptance criterion."""

    verdicts: list[ReviewVerdict] = Field(
        default=[], description="One entry per criterion of the list, each with its number."
    )
    base_verdicts: list[BaseVerdict] = Field(
        default=[], description="One entry per red play of the book as it stood at story start, each with its number."
    )
    flag_verdicts: list[FlagVerdict] = Field(
        default=[], description="One entry per declared flag difference the prompt lists, each with its number."
    )
    conflicts: list[RuleConflict] = Field(
        default=[], description="One entry per pair of rules that contradict each other. The workflow tells the operator each one."
    )
    notes: str = Field(default="", description="What you read and ran, in a few lines.")


class StoryCriteria(CoderResult):
    """`story_criteria`: the story's acceptance criteria, numbered from 1 in list order."""

    criteria: list[str] = []


class DependentBook(Result):
    """A book that reaches a call the story changed through the cross-book graph, the elements it reaches it from, and the plays that check them."""

    book: str = ""
    book_kind: str = "product"
    only: list[str] = []
    elements: list[str] = []
    paths: list[str] = []


class DependentPlays(CoderResult):
    """`play_dependents`: the dependent books played, the red ones, the journeys that outlived their own limit, and the plays owed because the copy could not judge them."""

    exit_code: int = 0
    output: str = ""
    red: list[str] = []
    owed: list[str] = []
    timeouts: list[str] = []


class BookPlan(CoderResult):
    """`book_plan`: what `ostler book affected` selects to play for one service, merged over its modules."""

    service: str = ""
    plan: Literal["none", "empty", "partial", "whole"] = "none"
    only: list[str] = []
    by_journey: list[str] = []
    direct: bool = False
    direct_journeys: list[str] = []
    direct_only: list[str] = []
    reached_calls: int = 0
    reached_journeys: int = 0
    reached_causes: list[str] = []
    dependents: list[DependentBook] = []
    whole: bool = False
    reason: str = ""
    owed: str = ""
    owed_reasons: list[str] = []
    read: str = ""
    uncovered: list[str] = []
    changed: int = 0
    not_judged: int = 0
    exit_code: int = 0
    output: str = ""


class StoryBase(CoderResult):
    """`story_base_of`: the commit the story's own work started from, or empty when none is found."""

    base: str = ""
    bases: dict[str, str] = {}


@dry_run(status="passed")
class DocumentationGate(CoderResult):
    """`verify-story-documentation.py` — the fail-closed conformance and grounding gate."""

    status: Literal["passed", "invalid"] = "invalid"
    notes: str = ""
    failures: list[str] = []


__all__ = [
    "BookDecisions",
    "FlagDifference",
    "FlagDifferences",
    "FlagVerdict",
    "FlagVerdictKind",
    "BasePlay",
    "BaseRed",
    "BaseVerdict",
    "BaseVerdictKind",
    "BookPaths",
    "BookPlan",
    "DependentBook",
    "DependentPlays",
    "BookPlay",
    "QaFinding",
    "QaOwnerResult",
    "BookScope",
    "CoveredServices",
    "QaReviewResult",
    "ReviewVerdict",
    "ReviewVerdictKind",
    "ServiceCalls",
    "StackBuilds",
    "StackStatus",
    "StackTarget",
    "StackTornDown",
    "StoryBase",
    "StoryCriteria",
    "DocumentationGate",
]
