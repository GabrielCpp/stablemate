"""Author prompts agree on who may decide previously unspecified behavior."""
from __future__ import annotations

from pathlib import Path

import pytest

import workhorse_workflows

AUTHOR = Path(workhorse_workflows.__file__).parent / "author"
STORY_PROMPTS = AUTHOR / "story_author" / "prompts"
ANGLES = AUTHOR / "pm" / "prompts" / "angles"


def _copies(name: str) -> list[Path]:
    found = sorted(AUTHOR.glob(f"*/prompts/{name}"))
    assert found, f"no flow ships {name} — the glob is looking in the wrong place"
    return found


def _id(path: Path) -> str:
    return f"{path.parent.parent.name}/{path.stem}"


def _prose(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("prompt", _copies("write-story.md"), ids=_id)
def test_writer_can_define_in_scope_behavior_without_prior_book_authority(prompt: Path) -> None:
    text = _prose(prompt)

    assert "Acceptance Criteria become the authoritative contract" in text
    assert "Absence from the service's book is not by itself a reason to block" in text
    assert "must not contradict existing documented behavior" in text


@pytest.mark.parametrize("prompt", _copies("write-story.md"), ids=_id)
def test_writer_leaves_rules_and_unchanged_behaviour_to_the_design_pages(prompt: Path) -> None:
    text = _prose(prompt)

    assert "Non-Functional Acceptance Criteria" not in text
    assert "{{ workhorse_var('design_pages') }}" in text
    assert "Leave out what stays the same" in text
    assert "the line states what is new and links that page" in text


@pytest.mark.parametrize("prompt", _copies("write-story.md"), ids=_id)
def test_writer_records_concise_grounded_technical_notes(prompt: Path) -> None:
    text = _prose(prompt)

    assert "Technical Notes" in text
    assert "path::symbol" in text
    assert "original or prior implementation" in text


def test_grounding_angle_does_not_demand_prior_citations_for_new_behavior() -> None:
    text = _prose(ANGLES / "story" / "grounding.md")

    assert "Do not fail new in-scope behavior because no earlier book entry defines it" in text
    assert "contradicts cited existing behavior" in text


def test_story_angles_respect_the_bare_minimum_story_boundary() -> None:
    grounding = _prose(ANGLES / "story" / "grounding.md")
    journey = _prose(ANGLES / "story" / "journey.md")

    assert "Do not demand endpoint names, request or response schemas" in grounding
    assert "Judge only the behavior changed by the covered seeds" in grounding
    assert "does not import every state or interaction" in journey
    assert "Existing guards, chrome, states and flows outside those covered seeds" in journey


@pytest.mark.parametrize("prompt", _copies("rework-story.md"), ids=_id)
def test_reworker_makes_in_scope_choices_instead_of_blocking(prompt: Path) -> None:
    text = _prose(prompt)

    assert "make the concrete choice in the Acceptance Criteria" in text
    assert "Do not block merely because the service's book is silent" in text


@pytest.mark.parametrize(
    ("prompt", "delivery"),
    [
        (AUTHOR / "epic_author/prompts/write-epic.md", "Author commits the work item once its turns finish"),
        (AUTHOR / "story_split/prompts/split-stories.md", "Author commits the work item once its turns finish"),
        (STORY_PROMPTS / "write-story.md", "Author commits the work item once its turns finish"),
        (STORY_PROMPTS / "design-mockup.md", "Author commits the work item once its turns finish"),
        (STORY_PROMPTS / "rework-story.md", "Author commits the work item once its turns finish"),
        (AUTHOR / "finalize/prompts/resolve-integrity.md", "Author validates and delivers after all authoring"),
        (AUTHOR / "epic_split/prompts/split-epics.md", "Author commits the split once its turns finish"),
        (AUTHOR / "epic_split/prompts/rework-epic-split.md", "Author commits the split once its turns finish"),
    ],
)
def test_mutating_turns_leave_validation_and_delivery_to_author(prompt: Path, delivery: str) -> None:
    text = _prose(prompt)

    assert "do not install dependencies, run repository-wide checks" in text
    assert "stage, commit, push, or alter branches/remotes" in text
    assert delivery in text


def test_epic_split_review_does_not_inherit_unrelated_planning_debt() -> None:
    scope = _prose(ANGLES / "epic-split" / "scope.md")
    inputs = _prose(AUTHOR / "pm/prompts/_inputs.md")

    assert "Do not edit any file" in inputs
    assert "bare skeleton" in scope


def test_epic_writer_records_the_seed_set_without_per_seed_graph_reloads() -> None:
    text = _prose(AUTHOR / "epic_author/prompts/write-epic.md")

    assert "Write or refine the complete seed set in one edit" in text
    assert "do not launch a separate `ostler seed add` process per seed" in text
    assert "following the installed artifact grammar" in text


@pytest.mark.parametrize("prompt", _copies("design-mockup.md"), ids=_id)
def test_mockup_inspection_does_not_leave_screenshot_collateral(prompt: Path) -> None:
    text = _prose(prompt)

    assert "Browser inspection is ephemeral" in text
    assert "Do not save screenshots, evidence, or rendered exports" in text
    assert "story-local `mockup.html` is this turn's only output" in text


BOOK_INCLUDE = '{% include "pm/prompts/books.md" %}'
BOOK_READERS = sorted(
    {
        *AUTHOR.glob("*/prompts/write-story.md"),
        *AUTHOR.glob("*/prompts/rework-story.md"),
        *AUTHOR.glob("*/prompts/design-mockup.md"),
        AUTHOR / "epic_author/prompts/write-epic.md",
        AUTHOR / "epic_split/prompts/split-epics.md",
        AUTHOR / "epic_split/prompts/rework-epic-split.md",
        AUTHOR / "epic_edit/prompts/plan-epic-edit.md",
        AUTHOR / "pm/prompts/_inputs.md",
        AUTHOR / "pm/prompts/answer.md",
    }
)


@pytest.mark.parametrize("prompt", BOOK_READERS, ids=lambda p: f"{p.parent.parent.name}/{p.stem}")
def test_a_prompt_that_writes_or_reviews_reads_the_book(prompt: Path) -> None:
    assert BOOK_INCLUDE in prompt.read_text(encoding="utf-8")


def test_the_book_partial_names_the_three_commands() -> None:
    text = _prose(AUTHOR / "pm/prompts/books.md")

    assert "`ostler book search <term> --service <module>" in text
    assert "`ostler book explain <module> <ClassName>`" in text
    assert "`ostler book decisions <module>`" in text
