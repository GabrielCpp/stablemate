"""The reports a later turn of the seat or of the review reads."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas.book_qa import BookPlan


def gate(name: str, notes: str) -> str:
    """One failed check, as the seat's next turn reads it."""
    return f"Check: {name}\n\n{notes.strip() or 'the check reported no detail.'}"


def uncovered_text(name: str, plan: BookPlan) -> str:
    """The changed files or functions of the story that no element of the book names."""
    listing = "\n".join(f"- `{entry}`" for entry in plan.uncovered)
    return (
        f"These changed files or functions of the story are named by no element of the book of `{name}`:\n\n{listing}\n\n"
        "Each changed file or function the story touched must be named by an element's `source=` or by an "
        "ignore pattern of the book. The plays cannot be selected until it is."
    )


def unnarrowed_text(owed_reasons: list[str]) -> str:
    """Nothing was played because the change could not be narrowed to a play."""
    return (
        "The story's change could not be narrowed to any play, so nothing was played and these are owed "
        "to the scheduled whole play:\n\n" + "\n".join(owed_reasons) + "\n\n"
        "State the change in an element a play reaches, so the selection can narrow to it."
    )


def unselected_text(total: int, plans: list[BookPlan]) -> str:
    """Nothing was played because the books select no play for the files the story changed."""
    text = (
        f"The story changed {total} files and the books select no play for them, so the book does not "
        "state what the story changed. State it in the book, or name the files in an ignore pattern."
    )
    reaches = [plan for plan in plans if plan.direct and (plan.reached_calls or plan.reached_journeys)]
    if reaches:
        text += (
            f"\n\nThe change reaches {sum(p.reached_calls for p in reaches)} call(s) and "
            f"{sum(p.reached_journeys for p in reaches)} journey(s) only through shared code or shared book "
            "definitions, and the scheduled whole play owes them. Add or edit the journey that states the "
            "story's claims, so the story plays it."
        )
    return text


__all__ = ["gate", "uncovered_text", "unnarrowed_text", "unselected_text"]
