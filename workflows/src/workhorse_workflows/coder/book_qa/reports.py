"""The reports a later turn of the seat or of the review reads."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas.qa import QaFinding


def gate(name: str, notes: str) -> str:
    """One failed check, as the seat's next turn reads it."""
    return f"Check: {name}\n\n{notes.strip() or 'the check reported no detail.'}"


def earlier_findings(findings: list[QaFinding]) -> str:
    """The findings an earlier pass recorded, as the seat's next turn reads them."""
    rows = "\n".join(f"- `{f.id}`, target `{f.target}`: {f.issue}" for f in findings)
    return gate(
        "the findings of the earlier pass",
        "An earlier pass of this story reported the findings below, and the developer has worked on the story since. "
        "Judge each again against the running app. Report a finding again only when the app still fails it. "
        "For each finding the app now meets, state the claim in the book as current behaviour and remove any "
        "known-defect entry the earlier pass wrote for it.\n\n" + rows,
    )


__all__ = ["earlier_findings", "gate"]
