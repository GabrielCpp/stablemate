"""Target-only milestones (`M/target/`): 4-pillar notes, journeys, undelivered gaps, and lossless close."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from author._scripted import write_epic, write_story, write_target_milestone
from ostler import deliveries
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.author.judge.check import count_journeys
from workhorse_workflows.author.milestone_line.close import close_milestone
from workhorse_workflows.author.story_shape.story_shape import check_story
from workhorse_workflows.author.story_split.design import undelivered
from workhorse_workflows.author.story_split.value import Story


ALL_TARGET_UNITS = [
    "target/manuals/checkout#U1 steps 1-2",
    "target/manuals/checkout#U2",
    "target/features/billing/invoices#late-fee-cap",
    "target/mockups/invoice-detail#late-fee-banner",
    "target/mockups/invoice-detail#layout",
    "target/systems/matching/scoring#reciprocal-rank",
]


def _story_obj(path: Path, sid: str = "s1") -> Story:
    return Story(id=sid, title=sid, path=str(path), lines=["R1"])


@pytest.mark.parametrize(
    "note_path",
    [
        "target/manuals/checkout.md",
        "target/features/billing/invoices.md",
        "target/mockups/invoice-detail.html",
        "target/systems/matching/scoring.md",
    ],
)
def test_target_notes_accepts_all_four_pillars(
    repo: Path, logger: logging.Logger, note_path: str
) -> None:
    write_target_milestone(repo)
    write_epic("epic-a", ["R1"])
    story_md = write_story(
        "epic-a",
        "s1",
        ["R1"],
        services=["account"],
        delivers=["target/manuals/checkout#U1 step 1"],
        notes=[note_path],
    )
    assert check_story(logger, _story_obj(story_md), "0001-checkout", str(repo)) == []


@pytest.mark.parametrize(
    "bad_path",
    [
        "target/manuals/missing.md",
        "target/other/stray.txt",
        "target/manuals/../../milestone.md",
    ],
)
def test_target_notes_rejects_missing_or_outside_target_paths(
    repo: Path, logger: logging.Logger, bad_path: str
) -> None:
    milestone_md = write_target_milestone(repo)
    stray = milestone_md.parent / "target" / "other" / "stray.txt"
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text("stray\n", encoding="utf-8")
    write_epic("epic-a", ["R1"])
    story_md = write_story(
        "epic-a",
        "s1",
        ["R1"],
        services=["account"],
        delivers=["target/manuals/checkout#U1 step 1"],
        notes=[bad_path],
    )
    faults = check_story(logger, _story_obj(story_md), "0001-checkout", str(repo))
    assert any(bad_path in fault for fault in faults)


def test_count_journeys_counts_target_manuals(repo: Path, logger: logging.Logger) -> None:
    milestone_md = write_target_milestone(repo)
    (milestone_md.parent / "target" / "manuals" / "billing.md").write_text(
        "---\nservices: [account]\n---\n# Billing\n\n"
        "## U3. Review invoice\n\n1. Opens billing.\n\n**Result:** Sees invoice.\n",
        encoding="utf-8",
    )
    assert count_journeys(logger, str(milestone_md.parent)) == 2


def test_undelivered_lists_all_four_target_pillars_without_duplicates(
    repo: Path, logger: logging.Logger
) -> None:
    write_target_milestone(repo, epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    places = undelivered(logger, "0001-checkout", str(repo)).places
    assert set(places) == set(ALL_TARGET_UNITS)
    assert len(places) == len(set(places))

    write_story(
        "epic-a",
        "s1",
        ["R1"],
        services=["account"],
        delivers=[
            "target/manuals/checkout#U1 step 1",
            "target/features/billing/invoices#late-fee-cap",
        ],
    )
    remaining = undelivered(logger, "0001-checkout", str(repo)).places
    assert "target/manuals/checkout#U1 step 2" in remaining
    assert "target/features/billing/invoices#late-fee-cap" not in remaining
    assert "target/systems/matching/scoring#reciprocal-rank" in remaining
    assert "target/mockups/invoice-detail#late-fee-banner" in remaining
    assert "target/mockups/invoice-detail#layout" in remaining


def test_undelivered_combines_check_split_missing_units(
    repo: Path, logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_target_milestone(repo, epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    monkeypatch.setattr(deliveries, "gaps", lambda graph, milestone: [])
    places = undelivered(logger, "0001-checkout", str(repo)).places
    assert "target/manuals/checkout#U1 step 1" in places
    assert "target/manuals/checkout#U2" in places
    assert "target/features/billing/invoices#late-fee-cap" in places
    assert "target/mockups/invoice-detail#late-fee-banner" in places
    assert "target/mockups/invoice-detail#layout" in places
    assert "target/systems/matching/scoring#reciprocal-rank" in places


def test_close_fails_on_incomplete_target_split_and_leaves_status_approved(
    repo: Path, logger: logging.Logger
) -> None:
    milestone_md = write_target_milestone(repo, epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    write_story(
        "epic-a",
        "s1",
        ["R1", "R2"],
        services=["account"],
        delivers=["target/manuals/checkout#U1 steps 1-2"],
    )
    with pytest.raises(WorkflowFailed, match="split check failed"):
        close_milestone(logger, "0001-checkout", str(repo))
    assert "status: approved" in milestone_md.read_text(encoding="utf-8")


def test_close_fails_on_step_prefix_order_violation(
    repo: Path, logger: logging.Logger
) -> None:
    milestone_md = write_target_milestone(repo, epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    write_story(
        "epic-a",
        "s1",
        ["R1"],
        services=["account"],
        delivers=[
            "target/manuals/checkout#U1 step 1",
            "target/manuals/checkout#U2",
            "target/features/billing/invoices#late-fee-cap",
        ],
    )
    write_story(
        "epic-a",
        "s2",
        ["R2"],
        services=["account"],
        delivers=[
            "target/manuals/checkout#U1 step 2",
            "target/mockups/invoice-detail#late-fee-banner",
            "target/mockups/invoice-detail#layout",
            "target/systems/matching/scoring#reciprocal-rank",
        ],
    )
    with pytest.raises(WorkflowFailed, match="prefix order"):
        close_milestone(logger, "0001-checkout", str(repo))
    assert "status: approved" in milestone_md.read_text(encoding="utf-8")


def test_close_passes_on_lossless_target_split(
    repo: Path, logger: logging.Logger
) -> None:
    milestone_md = write_target_milestone(repo, epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    write_story(
        "epic-a",
        "s1",
        ["R1"],
        services=["account"],
        delivers=[
            "target/manuals/checkout#U1 step 1",
            "target/manuals/checkout#U2",
            "target/features/billing/invoices#late-fee-cap",
        ],
    )
    write_story(
        "epic-a",
        "s2",
        ["R2"],
        services=["account"],
        depends=["s1"],
        delivers=[
            "target/manuals/checkout#U1 step 2",
            "target/mockups/invoice-detail#late-fee-banner",
            "target/mockups/invoice-detail#layout",
            "target/systems/matching/scoring#reciprocal-rank",
        ],
    )
    authored = close_milestone(logger, "0001-checkout", str(repo))
    assert authored.name == "0001-checkout"
    assert authored.status == "authored"
    assert "status: authored" in milestone_md.read_text(encoding="utf-8")
