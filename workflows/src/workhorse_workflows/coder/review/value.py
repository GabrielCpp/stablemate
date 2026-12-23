"""The review models: a reviewer's finding, where review turns run, the feedback inbox."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator, model_validator
from workhorse.pyflow import dry_run
from workhorse.worklist import WorkItem as Item

from workhorse_workflows.coder.role.result import CoderResult, Finding
from workhorse_workflows.kit.result import Result

ReviewCategory = Literal[
    "Bug",
    "Security",
    "Contract",
    "Performance",
    "Test",
    "Reuse",
    "Style",
]

ReviewWeight = Literal["blocking", "remark"]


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
    commits: list[str] = Field(
        default=[], description="The commits to read, when the range also holds other stories' commits. Empty reads the whole range."
    )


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
        description="Which category describes the finding: `Bug` for wrong behaviour, crash, race, "
        "unhandled error, data loss, regression or unmet acceptance criterion; `Security` for a "
        "trust-boundary, auth, injection or secret defect; `Contract` for a broken API, schema, "
        "event, layer boundary, service book rule or recorded decision; `Performance` for hot-path "
        "I/O amplification, N+1 queries or unbounded work; `Test` for missing coverage, a test that "
        "cannot fail, a weakened assertion or a broken double; `Reuse` for duplicated production "
        "logic repeating existing code; `Style` for naming, casing, initialisms, formatting, "
        "declaration shape, import order or cosmetic convention with no behavioural defect.",
    )
    source: str = Field(
        default="",
        description="Leave empty. The workflow names the reading that raised the candidate.",
    )


@dry_run(status="read")
class Reading(CoderResult):
    """`review-read.md`, `review-sequences.md` and `review-obligations.md`: the candidates one reading raised."""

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
        description="On `confirmed`, one of `Bug`, `Security`, `Contract`, `Performance`, `Test`, "
        "`Reuse` or `Style`. Empty on `dropped`.",
    )
    weight: ReviewWeight | None = Field(
        default=None,
        description="On `confirmed`, `blocking` when the change as it is leaves a person or a caller "
        "with a wrong result on an input that occurs. `remark` when it gives nobody a wrong result, or "
        "when you cannot tell. Empty on `dropped`.",
    )
    merged: list[int] = Field(
        default=[],
        description="The numbers of the other candidates that name the same defect, folded into this "
        "verdict. Empty when none do.",
    )

    @field_validator("category", "weight", mode="before")
    @classmethod
    def _empty_choice_is_none(cls, value: object) -> object:
        """A verifier that follows the description sends an empty string where it has no category or weight."""
        return None if value == "" else value

    @model_validator(mode="after")
    def _confirmed_is_complete(self) -> Verdict:
        """A confirmed verdict names its place, its repair, its category, its weight and what was read."""
        if self.outcome == "confirmed":
            missing = [
                name
                for name in ("evidence", "target", "issue", "repair")
                if not getattr(self, name).strip()
            ]
            if self.category is None:
                missing.append("category")
            if self.weight is None:
                missing.append("weight")
            if missing:
                raise ValueError(
                    f"verdict {self.number} is confirmed and leaves out: {', '.join(missing)}"
                )
        return self


class Mark(Result):
    """The verification's outcome for one defect the repair answered."""

    id: str = Field(description="The defect's id, as the prompt gives it.")
    outcome: Literal["closed", "open"] = Field(
        description="`closed` when the repair removes the defect, or the answer shows the claim "
        "was wrong or the story asks for the behaviour. `open` when neither.",
    )
    evidence: str = Field(
        description="What you read that settles it: the lines quoted or cited by `repo/path:line`. "
        "On `open`, what still fails.",
    )


@dry_run(status="verified")
class Verification(CoderResult):
    """`review-verify.md`: one verdict for each candidate, merged where two name one defect."""

    status: Literal["verified"] = Field(description="Always `verified`.")
    verdicts: list[Verdict] = Field(
        default=[],
        description="One verdict per candidate. A candidate folded into another verdict through "
        "`merged` has none of its own.",
    )
    marks: list[Mark] = Field(
        default=[],
        description="One mark per defect the prompt lists under the answered defects, under the "
        "id the prompt gives it. Empty when the prompt lists none.",
    )


class CheckoutState(CoderResult):
    """`checkout_state`: a digest of each repository's head and working tree."""

    states: dict[str, str] = {}
    porcelain: dict[str, str] = {}


class ReviewOutcome(CoderResult):
    """`review(work)`'s reply: what the reading found, and which answered defects it closed. A remark is a confirmed finding that blocks nothing. `of_build` says no earlier reading covered any of these commits."""

    status: Literal["clean", "findings", "unread"] = "clean"
    defects: list[Item] = []
    remarks: list[Item] = []
    closed: list[str] = []
    still_open: list[str] = []
    of_build: bool = False
    summary: str = ""


class StoryReview(CoderResult):
    """`<spec_dir>/review.json`: the story's latest review report, every report before it, the head each repo was read to first and last, and the count of what every reading found."""

    summary: str = ""
    report: ReviewOutcome = ReviewOutcome()
    earlier: list[ReviewOutcome] = []
    heads: dict[str, str] = {}
    first_heads: dict[str, str] = {}
    readings: int = 0
    confirmed: int = 0
    closed: int = 0
    remarks: int = 0


class Feedback(CoderResult):
    """`check_feedback` — an un-consumed operator note dropped into the run's inbox."""

    present: bool = False
    content: str = ""


__all__ = [
    "Candidate",
    "CheckoutState",
    "Feedback",
    "Mark",
    "Reading",
    "ReviewOutcome",
    "RepoRange",
    "ReviewCategory",
    "ReviewContext",
    "ReviewTarget",
    "StoryReview",
    "Verdict",
    "Verification",
]
