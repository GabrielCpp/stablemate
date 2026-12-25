"""The book lane's models: the checker's verdict, and what each play of the book returns."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.review.value import ReviewCategory
from workhorse_workflows.coder.role.result import CoderResult, Finding
from workhorse_workflows.kit.qa.schemas import StackStatus
from workhorse_workflows.kit.result import Result


class QaFinding(Finding):
    """One product defect the checker proved and hands back for the builder to fix."""

    id: str = Field(
        default="",
        description="Any stable handle. Reuse the same one when you restate a finding "
        "across passes.",
    )


class StackTornDown(CoderResult):
    """`release_copy` — the run is over, so the stack copy it leased need not outlive it."""

    torn_down: Literal["yes", "no", "skipped"] = "no"
    notes: str = ""


class StackCopy(CoderResult):
    """One copy of a stack: the folder that declares it, the name the run holds it under, and the services it runs."""

    near: str = ""
    lease: str = ""
    services: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)


class StackTarget(CoderResult):
    """`stack_target`: the copies this run holds, one per stack its services need."""

    copies: list[StackCopy] = Field(default_factory=list)

    def copy_of(self, service: str) -> StackCopy:
        """The copy that runs *service*, or the only one when the run holds a single copy."""
        if len(self.copies) == 1:
            return self.copies[0]
        return next((held for held in self.copies if service in held.services), StackCopy())

    @property
    def env(self) -> dict[str, str]:
        """What a command finds in its environment when the run holds one copy. With several, no copy is the default."""
        return self.copies[0].env if len(self.copies) == 1 else {}


class StackBuilds(CoderResult):
    """`stack_builds`: the services whose `build` names a path the code checkout lacks, one line each."""

    problems: list[str] = Field(default_factory=list)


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
    """`play_base`: the story's selection played on the books as they stood at story start, against the story's app, before anyone checks the story."""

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
    """One acceptance criterion as the checker judged it."""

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
    """One red play of the book as it stood at story start, as the checker judged it."""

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
    """One declared flag difference as the checker judged it."""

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


class QaDefect(Finding):
    """One thing the app does wrong, with the test that shows it."""

    breaks: Literal["criterion", "red play", "flag difference", "rule"] = Field(
        description="What the defect breaks. `rule` is a decision, a page of the books or behaviour that worked before the story."
    )
    number: int = Field(default=0, description="The number of the criterion, red play or flag difference in its list. 0 for a `rule`.")
    rule: str = Field(default="", description="For a `rule`: where it is stated and its words, quoted.")
    repo: str = Field(description="The path of the repository the test is in, as the list of repositories gives it.")
    test: str = Field(description="The failing test as `path::name`, the path relative to that repository.")
    command: str = Field(description="The shell command that runs this test alone, from the root of that repository.")
    failure: str = Field(description="The assertion line the command printed, copied word for word.")
    service: str = Field(default="", description="The covered service the test runs against. Required when the inputs list more than one stack copy.")


class QaRemark(Finding):
    """One thing worth a person's look that no failing test shows."""

    category: ReviewCategory = Field(description="The kind of remark.")
    cause: str = Field(description="What in the code brings it about, and why no test shows it.")


@dry_run(status="judged")
class QaCheckResult(CoderResult):
    """`review/prompts/review.md`: the checker's verdicts, defects and remarks on one finished story."""

    status: Literal["judged", "blocked"] = Field(
        description="`judged` when every entry of every list has its verdict. `blocked` only when the app could not be reached or read, with what you saw in `notes`."
    )
    verdicts: list[ReviewVerdict] = Field(
        default=[], description="One entry per criterion of the list, each with its number."
    )
    base_verdicts: list[BaseVerdict] = Field(
        default=[], description="One entry per red play of the book as it stood at story start, each with its number."
    )
    flag_verdicts: list[FlagVerdict] = Field(
        default=[], description="One entry per declared flag difference the prompt lists, each with its number."
    )
    defects: list[QaDefect] = Field(default=[], description="One entry per defect a failing test of yours shows.")
    remarks: list[QaRemark] = Field(default=[], description="What you would tell the owner and no failing test shows. It sends nothing back.")
    conflicts: list[RuleConflict] = Field(
        default=[], description="One entry per pair of rules that contradict each other. The workflow tells the operator each one."
    )
    notes: str = Field(default="", description="What you read and ran, in a few lines.")


class CheckRecord(CoderResult):
    """`check.json` in the spec dir: the commits a checker judged, the tests it wrote and what they show."""

    run: str = ""
    criteria: list[str] = []
    built: dict[str, str] = {}
    checked: dict[str, str] = {}
    tests: dict[str, list[str]] = {}
    defects: list[QaDefect] = []
    remarks: list[QaRemark] = []
    closed: bool = False


class CheckProof(CoderResult):
    """`prove_tests`: the record its tests made good, or what the run refused."""

    record: CheckRecord = CheckRecord()
    refused: str = ""
    changed: list[str] = []


class RecordProof(CoderResult):
    """`hold_tests`: the files where a test of the checker no longer reads as it wrote it, and its tests that fail."""

    __test__ = False

    changed: list[str] = []
    red: list[str] = []


class LimitRecord(CoderResult):
    """`note_overrun`: the stopped scenarios an earlier pass also stopped."""

    again: list[str] = []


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


class BookReadings(CoderResult):
    """`read_books`: what each covered service's book answered before a play, by service."""

    checks: dict[str, BookPlay] = {}
    decisions: dict[str, BookDecisions] = {}
    plans: dict[str, BookPlan] = {}


class StoryBase(CoderResult):
    """`story_base_of`: the commit the story's own work started from, or empty when none is found."""

    base: str = ""
    bases: dict[str, str] = {}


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
    "BookPlan",
    "BookReadings",
    "DependentBook",
    "DependentPlays",
    "BookPlay",
    "QaFinding",
    "BookScope",
    "CoveredServices",
    "CheckProof",
    "CheckRecord",
    "LimitRecord",
    "QaCheckResult",
    "QaDefect",
    "QaRemark",
    "RecordProof",
    "ReviewVerdict",
    "ReviewVerdictKind",
    "StackBuilds",
    "StackStatus",
    "StackCopy",
    "StackTarget",
    "StackTornDown",
    "StoryBase",
    "StoryCriteria",
]
