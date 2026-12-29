"""Amend mode (`--amend` / `Author(amend=True)`): selection guards and DONE-story preservation."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from _milestones import write_milestone
from author._scripted import Drive, Env, Writer, write_epic, write_story, write_target_milestone
from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.author.milestone_line.milestone_line import Author
from workhorse_workflows.author.request.request import select_milestone
from workhorse_workflows.author.start.command import main
from workhorse_workflows.kit import commit_paths
from workhorse_workflows.kit.paths import artifacts_root


def _setup_authored_target_with_gaps(repo: Path) -> tuple[Path, Path, Path]:
    """Create an authored target milestone with 2 epics, 2 DONE stories, 1 pending story, and 2 undelivered units."""
    milestone_md = write_target_milestone(repo, status="authored", epics=["epic-a", "epic-b"])
    write_epic("epic-a", ["R1"])
    done_a = write_story(
        "epic-a",
        "epic-a-done",
        ["R1"],
        services=["account"],
        status="Done",
        delivers=["target/manuals/checkout#U1 steps 1-2", "target/manuals/checkout#U2"],
        notes=["target/manuals/checkout.md"],
    )
    write_epic("epic-b", ["R2"])
    done_b = write_story(
        "epic-b",
        "epic-b-done",
        ["R2"],
        services=["account"],
        status="Done",
        delivers=["target/features/billing/invoices#late-fee-cap"],
        notes=["target/features/billing/invoices.md"],
    )
    write_story(
        "epic-b",
        "epic-b-pending",
        ["R2"],
        services=["account"],
        status="Not started",
        delivers=["target/mockups/invoice-detail#layout"],
        notes=["target/mockups/invoice-detail.html"],
    )
    commit_paths(artifacts_root(), "authored milestone", ".")
    return milestone_md, done_a, done_b


def test_select_milestone_amend_accepts_authored_target_with_undelivered_units(
    repo: Path, logger: logging.Logger
) -> None:
    _setup_authored_target_with_gaps(repo)
    with pytest.raises(ConfigError, match="must be `approved`"):
        select_milestone(logger, "0001-checkout", str(repo), amend=False)
    found = select_milestone(logger, "0001-checkout", str(repo), amend=True)
    assert found.name == "0001-checkout"


def test_select_milestone_amend_rejects_non_target_milestone_and_cli_exits_2(
    repo: Path, logger: logging.Logger, capsys: pytest.CaptureFixture[str]
) -> None:
    write_milestone(repo, status="authored", journeys=4)
    with pytest.raises(ConfigError, match="no `target/` folder"):
        select_milestone(logger, "account-access", str(repo), amend=True)
    with pytest.raises(SystemExit) as stopped:
        main(["run", "--amend"])
    assert stopped.value.code == 2
    assert "no `target/` folder" in capsys.readouterr().err


def test_select_milestone_amend_rejects_zero_undelivered_units_and_cli_exits_2(
    repo: Path, logger: logging.Logger, capsys: pytest.CaptureFixture[str]
) -> None:
    write_target_milestone(repo, status="authored", epics=["epic-a"])
    write_epic("epic-a", ["R1", "R2"])
    write_story(
        "epic-a",
        "s1",
        ["R1", "R2"],
        services=["account"],
        status="Done",
        delivers=[
            "target/manuals/checkout#U1 steps 1-2",
            "target/manuals/checkout#U2",
            "target/features/billing/invoices#late-fee-cap",
            "target/mockups/invoice-detail#late-fee-banner",
            "target/mockups/invoice-detail#layout",
            "target/systems/matching/scoring#reciprocal-rank",
        ],
    )
    with pytest.raises(ConfigError, match="no undelivered units"):
        select_milestone(logger, "0001-checkout", str(repo), amend=True)
    with pytest.raises(SystemExit) as stopped:
        main(["run", "--amend"])
    assert stopped.value.code == 2
    assert "no undelivered units" in capsys.readouterr().err


class AmendAgent(Writer):
    """Updates pending stories and adds new stories for gaps without touching DONE stories."""

    def rework_stories(self) -> dict[str, Any]:
        args = self.args[-1]
        eid = args["epic_id"]
        if eid == "epic-b":
            write_story(
                "epic-b",
                "epic-b-pending",
                ["R2"],
                services=["account"],
                delivers=[
                    "target/mockups/invoice-detail#layout",
                    "target/mockups/invoice-detail#late-fee-banner",
                ],
                notes=["target/mockups/invoice-detail.html"],
            )
            return {"stories": ["epic-b-done", "epic-b-pending"]}
        write_story(
            "epic-a",
            "epic-a-amend",
            ["R1"],
            services=["account"],
            delivers=["target/systems/matching/scoring#reciprocal-rank"],
            notes=["target/systems/matching/scoring.md"],
        )
        return {"stories": ["epic-a-done", "epic-a-amend"]}


def test_author_amend_preserves_done_stories_and_resplits_only_pending_and_gaps(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    milestone_md, done_a, done_b = _setup_authored_target_with_gaps(repo)
    before_a = done_a.read_text(encoding="utf-8")
    before_b = done_b.read_text(encoding="utf-8")
    gap_defect = {
        "kind": "missing",
        "breaks": "target/systems/matching/scoring#reciprocal-rank",
        "target": "epic epic-a",
        "repair": "deliver reciprocal rank scoring",
    }
    agent = AmendAgent({"read-gaps": [[gap_defect]]})

    drive_flow(Author(milestone="0001-checkout", amend=True), env(), agent)

    assert agent.counts["write-epics"] == 0
    assert agent.counts["read-epics"] == 0
    assert [a["epic_id"] for a in agent.args_for("rework-stories")] == ["epic-b", "epic-a"]
    assert "[DONE — DO NOT EDIT]" in agent.args_for("rework-stories")[0]["stories"]
    assert done_a.read_text(encoding="utf-8") == before_a
    assert done_b.read_text(encoding="utf-8") == before_b
    assert "status: authored" in milestone_md.read_text(encoding="utf-8")


class CorruptingAmendAgent(Writer):
    """Violates amend rules by modifying a DONE story."""

    def rework_stories(self) -> dict[str, Any]:
        write_story(
            "epic-b",
            "epic-b-done",
            ["R2"],
            services=["account"],
            status="Not started",
            delivers=["target/features/billing/invoices#late-fee-cap"],
        )
        return {"stories": ["epic-b-done", "epic-b-pending"]}


def test_author_amend_fails_if_turn_modifies_a_done_story(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    _setup_authored_target_with_gaps(repo)
    with pytest.raises(WorkflowFailed, match="amend modified DONE story"):
        drive_flow(Author(milestone="0001-checkout", amend=True), env(), CorruptingAmendAgent())
