"""The reports a later turn of the seat or of the review reads."""
from __future__ import annotations

from typing import Any

from workhorse_workflows.coder.qa.value import BaseRed, BookPlan, BookPlay, DependentPlays

DISAGREES_EXIT = 1


def gate(name: str, notes: str) -> str:
    """One failed check, as the seat's next turn reads it."""
    return f"Check: {name}\n\n{notes.strip() or 'the check reported no detail.'}"


def reported_red(play: BookPlay | DependentPlays, findings: list[dict[str, Any]]) -> bool:
    """Whether a red play is the developer's to answer, because the seat reported a claim the app does not meet."""
    return play.exit_code == DISAGREES_EXIT and bool(findings) and not play.timeouts


def overran_text(titles: list[str], output: str) -> str:
    """The play's output, under the choices of the turn that reads it when journeys outlived their own limit."""
    if not titles:
        return output
    listing = "\n".join(f"- `{title}`" for title in titles)
    return (
        f"These journeys did not end within their own limit, so the play stopped each one:\n\n{listing}\n\n"
        "A journey that was stopped neither passed nor failed, and the story does not pass until it ends. Find why it "
        "takes longer than planned, from the last step the output names. Then take one of these:\n\n"
        "- The journey needs more time than its limit: play it alone with more, "
        "`--journey <title> --partial --journey-minutes <n>`. A pass sets its next limit.\n"
        "- The journey is wrong, or waits on something that never comes: repair it in the book.\n"
        "- The app is slow or stuck: return a finding with the step and the time it took.\n"
        "- The cause is out of your reach: report `blocked` with what you saw.\n\n"
        "The same journey stopped again after this turn goes to the operator.\n\n" + output
    )


def overran_again_text(titles: list[str], output: str) -> str:
    """The question to the operator about journeys that outlived their own limit again after a turn looked into them."""
    listing = "\n".join(f"- `{title}`" for title in titles)
    return (
        f"These journeys outlived their own limit again, after a turn had looked into them:\n\n{listing}\n\n"
        "Say what to do with them. Your answer goes to the book turn.\n\n" + output
    )


def uncovered_text(name: str, plan: BookPlan) -> str:
    """The changed files or functions of the story that no element of the book names."""
    listing = "\n".join(f"- `{entry}`" for entry in plan.uncovered)
    return (
        f"These changed files or functions of the story are named by no element of the book of `{name}`:\n\n{listing}\n\n"
        "Each changed file or function the story touched must be named by an element's `source=` or by an "
        "ignore pattern of the book. The plays cannot be selected until it is."
    )


def unproven_text(paths: list[str]) -> str:
    """The question to the operator about a story whose changes no book covers."""
    listing = "\n".join(f"- `{path}`" for path in paths)
    return (
        f"No service book covers this story, so nothing was played. These are what it changed, or why that is unknown:\n\n{listing}\n\n"
        "Write the missing book or repair the one that should cover it, then answer, and QA looks again. "
        "When it still finds no book, your answer accepts the story as it stands."
    )


def reopened_text(names: list[str]) -> str:
    """The seat added cases to a list an earlier pass closed."""
    return (
        "An earlier pass wrote the cases that prove this story, and this pass replays them. "
        f"It added {', '.join(f'`{name}`' for name in names)}.\n\n"
        "Remove each one, and return no finding that rests on it. "
        "Name what it showed under the unreached states of the coverage plan."
    )


def left_red_text(reds: list[BaseRed], review: str) -> str:
    """The red plays an earlier pass left, for the turn that opens before anything is played again."""
    listing = "\n".join(f"- `{report}`" for report in dict.fromkeys(red.report for red in reds))
    return (
        f"The last pass ended with red plays, and nothing has played them since. Their reports:\n\n{listing}\n\n"
        f"`{review}` holds what the end review made of them. The developer has since repaired what the app had wrong. "
        "Settle every red step in this turn, before the play repeats them. Correct each step the book has wrong. "
        "Leave a step that waited on the repair as it is, because the next play judges it."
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


__all__ = ["gate", "left_red_text", "overran_again_text", "overran_text", "reopened_text", "uncovered_text", "unnarrowed_text", "unselected_text"]
