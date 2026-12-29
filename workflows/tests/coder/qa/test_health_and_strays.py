"""Core Spine discovery, pre-story book health gate, QA Core Spine + strict fail-on-skip, and promoted doc strays."""
from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _workspace import Workspace, cut_run_worktrees
from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import (
    FOOTER,
    JOURNEY,
    _Agent,
    _Book,
    _flow,
    _Stack,
    affected_report,
    book,
    index_text,
    lane,
    played_journeys,
    stack,
)
from coder.qa.test_surface_plan import _seed_proof
from workhorse_workflows.coder.qa import health, nodes as book_nodes, strays
from workhorse_workflows.coder.qa.value import StackCopy, StackStatus, StackTarget, StackTornDown

__all__ = ["book", "lane", "stack"]


def test_core_spine_entries_discovers_explicit_constant_and_naming_conventions(tmp_path: Path) -> None:
    explicit_root = tmp_path / "explicit"
    (explicit_root / "services" / "api").mkdir(parents=True)
    (explicit_root / "services" / "api" / "service.py").write_text(
        'CORE_SPINE = ["U0RealSignIn", "BaseNavSmoke"]\n',
        encoding="utf-8",
    )
    assert health.core_spine_entries("api", explicit_root) == ["U0RealSignIn", "BaseNavSmoke"]

    auto_root = tmp_path / "auto"
    (auto_root / "services" / "acme" / "web" / "journeys").mkdir(parents=True)
    (auto_root / "services" / "acme" / "web" / "journeys" / "auth.py").write_text(
        "class U0SignIn(Journey):\n    pass\n\nclass ShareAList(Journey):\n    pass\n",
        encoding="utf-8",
    )
    (auto_root / "services" / "acme" / "web" / "proving").mkdir(parents=True)
    (auto_root / "services" / "acme" / "web" / "proving" / "scenarios.py").write_text(
        '@scenario(id="auth_smoke")\ndef verify_login(qa):\n    pass\n',
        encoding="utf-8",
    )
    assert health.core_spine_entries("web", auto_root) == ["auth_smoke", "U0SignIn"]

    empty_root = tmp_path / "empty"
    (empty_root / "services" / "api").mkdir(parents=True)
    (empty_root / "services" / "api" / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")
    assert health.core_spine_entries("api", empty_root) == []


def test_check_book_health_runs_core_spine_with_fail_on_skip_and_releases_copy(
    repo: Path,
    tmp_path: Path,
    logger: logging.Logger,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (repo / "services" / "api").mkdir(parents=True)
    (repo / "services" / "api" / "service.py").write_text(
        'from ostler.words import about\nCORE_SPINE = ["U0SignIn"]\n',
        encoding="utf-8",
    )
    seen_env: list[dict[str, str]] = []
    seen_argv: list[list[str]] = []
    released: list[str] = []

    def fake_run_tool(argv: list[str], cwd: Any = None, env: dict[str, str] | None = None, timeout: float | None = None) -> Any:
        seen_argv.append(list(argv))
        seen_env.append(dict(env or {}))
        return type("Done", (), {"returncode": 0, "stdout": "ok\n", "stderr": ""})()

    monkeypatch.setattr(book_nodes, "run_tool", fake_run_tool)
    monkeypatch.setattr(
        health,
        "stack_target",
        lambda _log, story="", lease="", repo_dir="", services=None: StackTarget(
            copies=[StackCopy(near="api", lease=lease, services=list(services or []))]
        ),
    )
    monkeypatch.setattr(health, "ensure_stack", lambda _log, target, repo_dir="": StackStatus(ready="yes"))
    monkeypatch.setattr(
        health,
        "release_copy",
        lambda _log, target, repo_dir="": released.append(target.copies[0].lease) or StackTornDown(torn_down="yes"),
    )
    monkeypatch.delenv("OSTLER_BOOK_FAIL_ON_SKIP", raising=False)

    result = health.check_book_health(logger, run_dir=str(tmp_path / "run"), repo_dir=str(repo))

    assert result.healthy is True
    assert result.checked == ["api: U0SignIn"]
    assert len(released) == 1
    assert seen_argv[0][seen_argv[0].index("--only") + 1] == "U0SignIn"
    assert seen_env[0]["OSTLER_BOOK_FAIL_ON_SKIP"] == "1"
    assert "OSTLER_BOOK_FAIL_ON_SKIP" not in os.environ


def test_check_book_health_reports_unhealthy_and_releases_copy_when_core_spine_fails(
    repo: Path,
    tmp_path: Path,
    logger: logging.Logger,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (repo / "services" / "api").mkdir(parents=True)
    (repo / "services" / "api" / "service.py").write_text(
        'from ostler.words import about\nCORE_SPINE = ["U0SignIn"]\n',
        encoding="utf-8",
    )
    released: list[bool] = []
    monkeypatch.setattr(
        book_nodes,
        "run_tool",
        lambda argv, cwd=None, env=None, timeout=None: type(
            "Done", (), {"returncode": 1, "stdout": "FAIL U0SignIn: skipped (fail-on-skip)\n", "stderr": ""}
        )(),
    )
    monkeypatch.setattr(
        health,
        "stack_target",
        lambda _log, story="", lease="", repo_dir="", services=None: StackTarget(
            copies=[StackCopy(near="api", lease=lease, services=list(services or []))]
        ),
    )
    monkeypatch.setattr(health, "ensure_stack", lambda _log, target, repo_dir="": StackStatus(ready="yes"))
    monkeypatch.setattr(
        health,
        "release_copy",
        lambda _log, target, repo_dir="": released.append(True) or StackTornDown(torn_down="yes"),
    )

    result = health.check_book_health(logger, run_dir=str(tmp_path / "run"), repo_dir=str(repo))

    assert result.healthy is False
    assert any("U0SignIn" in problem for problem in result.problems)
    assert released == [True]


def test_qa_play_prepends_deduped_core_spine_and_passes_fail_on_skip_env(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", 'CORE_SPINE = ["U0SignIn"]\n')
    scripted = book(plans={"services.api": affected_report(by_journey=[JOURNEY])}, on_run=_seed_proof)
    monkeypatch.setattr("coder.qa.test_flow.index_text", lambda module: index_text(module, ("U0SignIn", JOURNEY)))
    captured_envs: list[dict[str, str]] = []
    orig_run_tool = book_nodes.run_tool

    def recording(argv: list[str], cwd: Any = None, env: dict[str, str] | None = None, timeout: float | None = None) -> Any:
        if "run" in argv:
            captured_envs.append(dict(env or {}))
        return orig_run_tool(argv, cwd=cwd, env=env, timeout=timeout)

    monkeypatch.setattr(book_nodes, "run_tool", recording)
    agent = _Agent(lane, built="")
    agent.build("services/api/records.py", "# changed\n", footer=FOOTER)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert played_journeys(argv) == ["U0SignIn", JOURNEY]
    assert captured_envs and captured_envs[0]["OSTLER_BOOK_FAIL_ON_SKIP"] == "1"


def test_strays_allows_promoted_product_and_system_docs_and_commits_them(
    workspace: Workspace,
    tmp_path: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    write(workspace.artifacts / "services" / "api" / "api" / "service.py", "SERVICE = 1\n")
    git(workspace.artifacts, "add", "-A")
    git(workspace.artifacts, "commit", "-qm", "seed service book")
    trees = cut_run_worktrees(workspace, tmp_path / "trees", "milestone/MS-0001", git)

    write(trees.artifacts / "products" / "acme" / "manuals" / "auth.md", "# Auth Manual\n")
    write(trees.artifacts / "products" / "acme" / "features" / "auth" / "sign-in.md", "# Sign In\n")
    write(trees.artifacts / "products" / "acme" / "mockups" / "login.html", "<div/>\n")
    write(trees.artifacts / "services" / "api" / "systems" / "auth" / "session.md", "# Session\n")

    changes = strays.qa_changes(["api"], repo_dir=str(trees.api))

    assert changes.refused == ""
    assert set(changes.inside) >= {
        "products/acme/manuals/auth.md",
        "products/acme/features/auth/sign-in.md",
        "products/acme/mockups/login.html",
        "services/api/systems/auth/session.md",
    }

    committed = book_nodes.commit_service_book(
        logger,
        ["api"],
        story_slug="STORY-1",
        story_id="ID-STORY-1",
        repo_dir=str(trees.api),
    )
    assert committed.committed and not committed.refused
    assert git(trees.artifacts, "status", "--porcelain").stdout.strip() == ""


def test_strays_in_repo_book_home_allows_product_and_systems_but_refuses_code(
    repo: Path,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    write(repo / "services" / "api" / "service.py", "SERVICE = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed book")

    write(repo / "product" / "manuals" / "flow.md", "# Flow\n")
    write(repo / "services" / "systems" / "auth" / "session.md", "# Session\n")
    ok = strays.qa_changes(["api"], repo_dir=str(repo))
    assert ok.refused == ""
    assert {"product/manuals/flow.md", "services/systems/auth/session.md"} <= set(ok.inside)

    write(repo / "src" / "rogue.py", "x = 1\n")
    bad = strays.qa_changes(["api"], repo_dir=str(repo))
    assert "src/rogue.py" in bad.refused


def test_dev_build_prompt_teaches_target_promotion_real_sign_in_and_systems_only_check() -> None:
    prompt_path = (
        Path(__file__).resolve().parents[3]
        / "src"
        / "workhorse_workflows"
        / "coder"
        / "dev"
        / "prompts"
        / "dev-build.md"
    )
    text = prompt_path.read_text(encoding="utf-8")

    assert "target/{manuals,features,mockups}/" in text
    assert "products/<product>/{manuals,features,mockups}/" in text
    assert "target/systems/" in text
    assert "services/<repo>/systems/" in text
    assert "proving/scenarios.py" in text
    assert "real UI sign-in" in text
    assert "never use backstage token injection or direct DB login shortcuts" in text
    assert "ostler system-design check" in text and "only on `systems/` pages" in text
