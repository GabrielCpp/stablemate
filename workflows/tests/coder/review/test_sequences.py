"""The `review` flow's walk across repeated calls and moving inputs, in a turn of its own at high depth."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

from coder.review.scripted import (
    OBLIGATIONS,
    READ,
    SEQUENCES,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    cut,
    failure,
    read,
    verified,
)
from workhorse_workflows.coder.review.flow import Review

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]


def test_a_high_depth_adds_the_sequences_turn_and_checks_its_candidates(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A broad reading skips the walks across calls and moving inputs, so a turn of its own takes them."""
    agent = ScriptedAgent(
        {
            READ: [read(candidate())],
            SEQUENCES: [read(candidate("api/main.go:9", "a superseded save overwrites the newer one"))],
            VERIFY: [verified(confirmed(1), confirmed(2, "api/main.go:9"))],
        }
    )

    report = drive_as(Review(base="main", depth="high"), env(), agent)

    assert agent.calls == [READ, SEQUENCES, VERIFY], agent.calls
    assert agent.args_for(READ)[0]["sequences_turn"] is True
    assert [c["source"] for c in agent.args_for(VERIFY)[0]["candidates"]] == [
        "stablemate-brief",
        "stablemate-sequences",
    ]
    assert len(report.findings) == 2, report


def test_a_medium_depth_keeps_the_sequences_in_the_one_reading(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """Below high the brief carries the walks itself, so no turn is added."""
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(base="main", depth="medium"), env(), agent)

    assert agent.counts() == {READ: 1}, agent.counts()
    assert agent.args_for(READ)[0]["sequences_turn"] is False


def test_the_sequences_turn_runs_before_the_obligations_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive
) -> None:
    """Each focused reading adds its candidates, and one check reads them all."""
    agent = ScriptedAgent(
        {
            READ: [read(candidate())],
            SEQUENCES: [read(candidate("api/main.go:9", "a cached flag never refreshes"))],
            OBLIGATIONS: [read(candidate("api/main.go:5", "the story's retry is missing"))],
            VERIFY: [verified(confirmed(1), confirmed(2, "api/main.go:9"), confirmed(3, "api/main.go:5"))],
        }
    )

    drive_as(
        Review(base="main", story=story, reviewer="claude-code-review", depth="high"),
        env(),
        agent,
        cli="claude",
    )

    assert agent.calls == [READ, SEQUENCES, OBLIGATIONS, VERIFY], agent.calls
    assert [c["source"] for c in agent.args_for(VERIFY)[0]["candidates"]] == [
        "claude-code-review",
        "stablemate-sequences",
        "stablemate-obligations",
    ]


def test_a_sequences_turn_that_fails_twice_is_a_shortfall_and_the_reading_is_still_checked(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A focused reading that never answers weakens the review, and the broad reading still counts."""
    agent = ScriptedAgent(
        {READ: [read(candidate())], SEQUENCES: [failure(), cut()], VERIFY: [verified(confirmed(1))]}
    )

    report = drive_as(Review(base="main", depth="high"), env(), agent)

    assert agent.counts() == {READ: 1, SEQUENCES: 2, VERIFY: 1}, agent.counts()
    assert report.status == "findings", report
    assert any("the sequences reading failed twice" in s for s in report.shortfalls), report.shortfalls
