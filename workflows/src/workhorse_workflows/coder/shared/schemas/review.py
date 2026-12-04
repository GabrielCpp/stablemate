"""The review models: a reviewer's finding, where review turns run, the feedback inbox."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator, model_validator
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.shared.schemas._base import CoderResult, Finding
from workhorse_workflows.kit.result import Result

ReviewCategory = Literal["Bug", "Standard", "Reuse"]


class ReviewFinding(Finding):
    """A code-review finding: the base contract, plus which lens caught it and how sure it is."""

    category: ReviewCategory = Field(
        description="Which lens caught it. `Reuse` covers both duplicated code and a missed "
        "utility; the implementation reviewer selects on it to report those separately.",
    )

    score: int = Field(
        default=0,
        description="The 0-100 confidence you scored it. Report every finding you scored, "
        "whatever it scored: the flow splits the list on this number, so a low score demotes "
        "a finding to advisory context, while one you drop yourself reaches nobody.",
    )


class ReviewContext(CoderResult):
    """`resolve-review-context.py` — where the review turns run, and what they may read."""

    docs_repo_path: str = ""
    affected_repo_paths: list[str] = []


class RepoRange(Result):
    """One repository under review: where it is and the range its diff spans."""

    path: str = Field(description="The repository's root directory.")
    base: str = Field(description="The git ref the change is measured from.")
    head: str = Field(description="The full sha the change ends at.")
    dirty: bool = Field(description="Whether the working tree holds changes that no commit carries.")


class ReviewTarget(CoderResult):
    """`resolve_review_target`: the repositories to review and the story they answer to, when there is one."""

    repos: list[RepoRange] = []
    story_id: str = ""
    story_path: str = ""
    spec_dir: str = ""
    workspace_paths: list[str] = Field(
        default=[], description="Every workspace repo that could be read, the ones with no change included."
    )
    skipped: list[str] = Field(default=[], description="One reason for each repo left out of the review.")
    unreadable: bool = Field(default=False, description="Whether a repo was left out because it could not be read.")


class Candidate(Finding):
    """One claimed defect, before anything has checked it."""

    category: ReviewCategory = Field(
        description="Which lens caught it: `Bug` for a defect in behaviour, `Standard` for a rule an "
        "installed standard states, `Reuse` for code that repeats code the tree already has.",
    )
    source: str = Field(
        default="",
        description="Leave empty. The workflow names the reading that raised the candidate.",
    )


@dry_run(status="read")
class Reading(CoderResult):
    """`review-read.md` and `review-obligations.md`: the candidates one reading raised."""

    status: Literal["read", "unavailable"] = Field(
        description="`read` when you read the change and report its candidates, which may be none. "
        "`unavailable` only when the reviewer skill the prompt names is not loaded in this session.",
    )
    reviewer: str = Field(
        default="",
        description="The name of the reviewer that read the change, as the prompt names it.",
    )
    candidates: list[Candidate] = Field(
        default=[],
        description="Every defect you can point at, most certain first. Empty when you found none.",
    )
    notes: str = Field(
        default="",
        description="What you read and could not read. Empty when nothing was left unread.",
    )


class Verdict(Result):
    """One candidate's outcome after a fresh reading of the code it names."""

    number: int = Field(description="The candidate's number in the list, counted from 1.")
    outcome: Literal["confirmed", "dropped"] = Field(
        description="`confirmed` when the change introduced the defect or newly exposes it one hop "
        "outside the diff, the affected code is named by path and line, and the author would fix it "
        "if told. `dropped` otherwise.",
    )
    evidence: str = Field(
        description="What you read that settles it: the lines quoted or cited by `repo/path:line`. "
        "On `dropped`, the reason it does not hold.",
    )
    target: str = Field(
        default="",
        description="On `confirmed`, where the defect is, as `repo/path:line`. Empty on `dropped`.",
    )
    issue: str = Field(
        default="",
        description="On `confirmed`, what is wrong there and what it breaks. Empty on `dropped`.",
    )
    repair: str = Field(
        default="",
        description="On `confirmed`, the smallest change that closes it. Empty on `dropped`.",
    )
    category: ReviewCategory | None = Field(
        default=None,
        description="On `confirmed`, `Bug`, `Standard` or `Reuse`. Empty on `dropped`.",
    )
    merged: list[int] = Field(
        default=[],
        description="The numbers of the other candidates that name the same defect, folded into this "
        "verdict. Empty when none do.",
    )

    @field_validator("category", mode="before")
    @classmethod
    def _empty_category_is_none(cls, value: object) -> object:
        """A verifier that follows the description sends an empty string where it has no category."""
        return None if value == "" else value

    @model_validator(mode="after")
    def _confirmed_is_complete(self) -> Verdict:
        """A confirmed verdict names its place, its repair, its category and what was read."""
        if self.outcome == "confirmed":
            missing = [
                name
                for name in ("evidence", "target", "issue", "repair")
                if not getattr(self, name).strip()
            ]
            if self.category is None:
                missing.append("category")
            if missing:
                raise ValueError(
                    f"verdict {self.number} is confirmed and leaves out: {', '.join(missing)}"
                )
        return self


@dry_run(status="verified")
class Verification(CoderResult):
    """`review-verify.md`: one verdict for each candidate, merged where two name one defect."""

    status: Literal["verified"] = Field(description="Always `verified`.")
    verdicts: list[Verdict] = Field(
        default=[],
        description="One verdict per candidate. A candidate folded into another verdict through "
        "`merged` has none of its own.",
    )


class CheckoutState(CoderResult):
    """`checkout_state`: a digest of each repository's head and working tree."""

    states: dict[str, str] = {}


class ReviewReport(CoderResult):
    """`write_review_report`: what the operator receives, and the file it was written to."""

    status: Literal["clean", "findings", "unverified", "unread", "nothing"] = "nothing"
    findings: list[ReviewFinding] = []
    confirmed: list[Verdict] = []
    dropped: list[Verdict] = []
    unverified: list[Candidate] = []
    cli: str = ""
    reviewer: str = ""
    power: str = ""
    shortfalls: list[str] = []
    reviewed: list[RepoRange] = []
    seconds: float = 0.0
    summary: str = ""
    report_path: str = ""


class Progress(Result):
    """What a review run carries between its steps: who read, what fell short, the seconds spent, the checkouts it started from."""

    reviewer: str = ""
    shortfalls: tuple[str, ...] = ()
    seconds: float = 0.0
    before: dict[str, str] | None = None

    def spent(self, seconds: float) -> Progress:
        """This progress with `seconds` more spent."""
        return self.model_copy(update={"seconds": self.seconds + seconds})

    def noted(self, *notices: str) -> Progress:
        """This progress with `notices` added to its shortfalls."""
        return self.model_copy(update={"shortfalls": (*self.shortfalls, *notices)})


class Decided(Result):
    """What the verification settled: the verdicts that held, the ones dropped, the candidates no verdict covers."""

    confirmed: tuple[Verdict, ...] = ()
    dropped: tuple[Verdict, ...] = ()
    unverified: tuple[Candidate, ...] = ()


class ClosingFinding(Result):
    """One confirmed finding the closing reading is handed, with the developer's answer to it."""

    id: str = Field(description="The finding's id, as the answer file heads it.")
    target: str = Field(default="", description="Where the defect was reported.")
    issue: str = Field(default="", description="What was reported wrong there.")
    repair: str = Field(default="", description="The change the reviewer proposed.")
    answer: str = Field(default="", description="The developer's answer to it, as the answer file gives it.")


class Mark(Result):
    """The closing reading's outcome for one confirmed finding."""

    id: str = Field(description="The finding's id, as the prompt gives it.")
    outcome: Literal["closed", "decline-accepted", "open"] = Field(
        description="`closed` when the repair removes the defect. `decline-accepted` when the "
        "answer shows the claim was wrong or the story asks for the behaviour. `open` when neither.",
    )
    evidence: str = Field(
        description="What you read that settles it: the lines quoted or cited by `repo/path:line`. "
        "On `open`, what still fails.",
    )


@dry_run(marks=[])
class Closing(CoderResult):
    """`review-close.md`: one mark for each confirmed finding the repair was read against."""

    marks: list[Mark] = Field(
        default=[],
        description="One mark per finding the prompt lists, under the id the prompt gives it.",
    )


class StoryReview(CoderResult):
    """`<spec_dir>/review.json`: the story's review report, the work items its confirmed findings became and their marks."""

    summary: str = ""
    report: ReviewReport = ReviewReport()
    filed: list[str] = []
    marks: list[Mark] = []


class SendBack(CoderResult):
    """The heads each repo held before a repair the review reads again, a QA send-back's or the review findings', and whether that repair was read since."""

    bases: dict[str, str] = {}
    read: bool = False


class Feedback(CoderResult):
    """`check_feedback` — an un-consumed operator note dropped into the run's inbox."""

    present: bool = False
    content: str = ""


__all__ = [
    "SendBack",
    "Candidate",
    "CheckoutState",
    "Closing",
    "ClosingFinding",
    "Decided",
    "Feedback",
    "Mark",
    "Progress",
    "Reading",
    "RepoRange",
    "ReviewCategory",
    "ReviewContext",
    "ReviewFinding",
    "ReviewReport",
    "ReviewTarget",
    "StoryReview",
    "Verdict",
    "Verification",
]
