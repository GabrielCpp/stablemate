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
    rule: str = Field(
        default="",
        description="On `confirmed`, the approved rule or outcome the code breaks, in one sentence that covers "
        "every input it holds for and not only this one. Empty when nothing approved states it.",
    )
    source: str = Field(
        default="",
        description="Where `rule` is approved: the acceptance criterion, the book element, the decision, the "
        "manual step, the design or product page, the published standard one of them names, or the base commit for what worked before. Empty when `rule` is.",
    )
    met: Literal["use", "rare", "incident", "contrived"] | None = Field(
        default=None,
        description="On `confirmed`, who runs into it: `use` for a person or a program using the product for what "
        "it is for, in a way many of its users do, `rare` for a real one whose input, setting or tool few of its "
        "users have, `incident` for ordinary input while something around the product fails or overlaps, "
        "`contrived` for an input, a volume or a hand on the product's own files made to find the gap.",
    )
    moment: str = Field(
        default="",
        description="On `confirmed`, that moment in one sentence: who they are, what they were doing, and why "
        "their input or timing had this shape. On `contrived`, how the input is made.",
    )
    loss: Literal["lost", "exposed", "wrong", "none"] | None = Field(
        default=None,
        description="On `confirmed`, what that person has lost afterwards: `lost` for something they had or were "
        "told was saved, `exposed` for something private or protected reached by someone else, `wrong` for "
        "something other than what was promised with nothing telling them, `none` otherwise.",
    )
    category: ReviewCategory | None = Field(
        default=None,
        description="On `confirmed`, one of `Bug`, `Security`, `Contract`, `Performance`, `Test`, "
        "`Reuse` or `Style`. Empty on `dropped`.",
    )
    merged: list[int] = Field(
        default=[],
        description="The numbers of the other candidates that name the same defect, folded into this "
        "verdict. Empty when none do.",
    )

    @property
    def owed(self) -> bool:
        """Whether the story goes back for it: an approved rule is broken, and what is lost outweighs how few would meet it."""
        if not self.rule.strip() or self.loss in (None, "none"):
            return False
        if self.met == "contrived":
            return self.loss == "exposed"
        if self.met == "rare":
            return self.loss in ("exposed", "lost")
        return True

    @field_validator("category", "met", "loss", mode="before")
    @classmethod
    def _empty_choice_is_none(cls, value: object) -> object:
        """A verifier that follows the description sends an empty string where it has no category."""
        return None if value == "" else value

    @model_validator(mode="after")
    def _confirmed_is_complete(self) -> Verdict:
        """A confirmed verdict names its place, its category, who meets it and what was read, and a rule it breaks names its source."""
        if self.outcome == "confirmed":
            missing = [
                name
                for name in ("evidence", "target", "issue", "moment")
                if not getattr(self, name).strip()
            ]
            missing += [name for name in ("category", "met", "loss") if getattr(self, name) is None]
            if self.rule.strip() and not self.source.strip():
                missing.append("source")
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
    porcelain: dict[str, str] = {}


class ReviewOutcome(CoderResult):
    """`review(work)`'s reply: the cases an approved rule asks for, the remarks nothing approved covers, and the commit each repo was read up to."""

    status: Literal["clean", "findings", "unread"] = "clean"
    cases: list[Item] = []
    remarks: list[Item] = []
    read: dict[str, str] = {}
    summary: str = ""


__all__ = [
    "Candidate",
    "CheckoutState",
    "Reading",
    "ReviewOutcome",
    "RepoRange",
    "ReviewCategory",
    "ReviewTarget",
    "Verdict",
    "Verification",
]
