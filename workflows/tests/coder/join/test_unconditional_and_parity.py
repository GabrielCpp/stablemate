"""Unconditional Join play (`always_play=True`), Core Spine in `play_base`, and `--final` target split parity."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _stacked import Git, _commit
from coder.join.conftest import BRANCH, Plays
from coder.qa.test_flow import _Book, _spec_dir, affected_report, book, index_text, lane, played_journeys
from coder.settle.conftest import World, github, world
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.join.join import Join
from workhorse_workflows.coder.join.move import check_final_split
from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.qa.base import play_base
from workhorse_workflows.coder.qa.value import StackCopy, StackTarget

__all__ = ["book", "github", "lane", "world"]

TARGET_MANUAL = """---
services: [api]
---

# Auth Manual

## U1. Sign in

1. Open the app and submit credentials.
Result: The user lands on the home screen.
"""

TARGET_FEATURE = """# Auth Rules

## Session Timeout

Sessions expire after 30 minutes of inactivity.
"""

TARGET_SYSTEM = """# Auth Engine

## Token Verification

Verify every bearer token against the issuer signing key.
"""

TARGET_MOCKUP = '<div data-delivers="login-form"><button>Sign in</button></div>\n'


def _seed_target_milestone(
    book_root: Path,
    *,
    promote_all: bool = True,
) -> str:
    milestone = "0001-launch"
    product_root = book_root / "products" / "acme"
    m_dir = product_root / "milestones" / milestone
    (m_dir / "target" / "manuals").mkdir(parents=True, exist_ok=True)
    (m_dir / "target" / "features" / "auth").mkdir(parents=True, exist_ok=True)
    (m_dir / "target" / "systems" / "auth").mkdir(parents=True, exist_ok=True)
    (m_dir / "target" / "mockups").mkdir(parents=True, exist_ok=True)

    (m_dir / "milestone.md").write_text(
        "---\nid: MS-0001\ntype: milestone\nstatus: authored\nepics: [EPIC-1]\n---\n\n# Launch\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "manuals" / "auth.md").write_text(TARGET_MANUAL, encoding="utf-8")
    (m_dir / "target" / "features" / "auth" / "rules.md").write_text(TARGET_FEATURE, encoding="utf-8")
    (m_dir / "target" / "systems" / "auth" / "engine.md").write_text(TARGET_SYSTEM, encoding="utf-8")
    (m_dir / "target" / "mockups" / "login.html").write_text(TARGET_MOCKUP, encoding="utf-8")

    epic_dir = book_root / "epics" / "EPIC-1"
    story_dir = epic_dir / "stories" / "STORY-1"
    story_dir.mkdir(parents=True, exist_ok=True)
    (epic_dir / "epic.md").write_text(
        "---\nid: EPIC-1\ntitle: Auth\nstatus: active\n---\n\n# Auth\n\n## Stories\n\n### STORY-1\n\n- title: One\n- id: ID-STORY-1\n",
        encoding="utf-8",
    )
    (story_dir / "story.md").write_text(
        "---\n"
        "id: ID-STORY-1\n"
        "type: story\n"
        "services: [api]\n"
        "delivers:\n"
        "  - target/manuals/auth#U1 step 1\n"
        "  - target/features/auth/rules#session-timeout\n"
        "  - target/systems/auth/engine#token-verification\n"
        "  - target/mockups/login#login-form\n"
        "---\n\n# Story One\n",
        encoding="utf-8",
    )

    if promote_all:
        (product_root / "manuals").mkdir(parents=True, exist_ok=True)
        (product_root / "manuals" / "auth.md").write_text(TARGET_MANUAL, encoding="utf-8")
        (product_root / "features" / "auth").mkdir(parents=True, exist_ok=True)
        (product_root / "features" / "auth" / "rules.md").write_text(TARGET_FEATURE, encoding="utf-8")
        (product_root / "mockups").mkdir(parents=True, exist_ok=True)
        (product_root / "mockups" / "login.html").write_text(TARGET_MOCKUP, encoding="utf-8")
        (book_root / "services" / "api" / "systems" / "auth").mkdir(parents=True, exist_ok=True)
        (book_root / "services" / "api" / "systems" / "auth" / "engine.md").write_text(TARGET_SYSTEM, encoding="utf-8")
        (book_root / "services" / "api" / "product.yml").write_text("product: acme\n", encoding="utf-8")
    return milestone


def test_join_with_always_play_plays_unmoved_branch(
    world: World,
    git: Git,
    plays: Plays,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    trees = world.cut(BRANCH)
    _commit(git, trees["api"], "own.py")

    result = drive_flow(Join(branch=BRANCH, always_play=True, operator_mode="operator"), env(name="join-always"), None)

    assert result.reds == []
    assert len(plays.played) == 1, plays.played
    assert plays.released == 1


def test_join_runs_final_split_parity_and_fails_when_promoted_units_are_missing(
    world: World,
    git: Git,
    plays: Plays,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    trees = world.cut(BRANCH)
    _commit(git, trees["api"], "own.py")
    book_tree = world.book(BRANCH)
    milestone = _seed_target_milestone(book_tree, promote_all=False)
    git(book_tree, "add", "-A")
    git(book_tree, "commit", "-qm", "seed unpromoted target milestone")

    result = drive_flow(
        Join(branch=BRANCH, always_play=True, milestone=milestone, operator_mode="operator"),
        env(name="join-parity-red"),
        None,
    )

    assert result.reds, "expected final parity errors when promoted docs are missing"
    assert all(red.service == "milestone" for red in result.reds)
    assert any("final parity" in red.report for red in result.reds)


def test_join_passes_final_split_parity_when_all_four_target_pillars_are_promoted(
    world: World,
    git: Git,
    plays: Plays,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    trees = world.cut(BRANCH)
    _commit(git, trees["api"], "own.py")
    book_tree = world.book(BRANCH)
    milestone = _seed_target_milestone(book_tree, promote_all=True)
    git(book_tree, "add", "-A")
    git(book_tree, "commit", "-qm", "seed fully promoted target milestone")

    result = drive_flow(
        Join(branch=BRANCH, always_play=True, milestone=milestone, operator_mode="operator"),
        env(name="join-parity-green"),
        None,
    )

    assert result.reds == [], result.reds
    assert len(plays.played) == 1


def test_check_final_split_is_noop_when_milestone_has_no_target(
    repo: Path,
    logger: logging.Logger,
) -> None:
    played = check_final_split(logger, "nonexistent-milestone", repo_dir=str(repo))
    assert played.reds == []


def test_play_base_prepends_core_spine_and_passes_fail_on_skip(
    lane: Path,
    book: Callable[..., _Book],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (lane / "services" / "api" / "service.py").write_text('CORE_SPINE = ["U0SignIn"]\n', encoding="utf-8")
    scripted = book(plans={"services.api": affected_report(only=["ListX"], by_journey=["ShareAList"])})
    monkeypatch.setattr("coder.qa.test_flow.index_text", lambda module: index_text(module, ("U0SignIn", "ShareAList")))
    seen_envs: list[dict[str, str]] = []
    orig_run_tool = book_nodes.run_tool

    def recording(argv: list[str], cwd: Any = None, env: dict[str, str] | None = None, timeout: float | None = None) -> Any:
        if "run" in argv:
            seen_envs.append(dict(env or {}))
        return orig_run_tool(argv, cwd=cwd, env=env, timeout=timeout)

    monkeypatch.setattr(book_nodes, "run_tool", recording)
    stack = StackTarget(copies=[StackCopy(near="api", lease="copy-1", services=["api"])])

    result = play_base(logging.getLogger("test"), ["api"], stack, str(_spec_dir()), repo_dir=str(lane))

    assert result.reds == []
    journey_run = next(argv for argv in scripted.argv["run"] if "--journey" in argv)
    assert played_journeys(journey_run) == ["U0SignIn", "ShareAList"]
    assert all(env_map.get("OSTLER_BOOK_FAIL_ON_SKIP") == "1" for env_map in seen_envs)
