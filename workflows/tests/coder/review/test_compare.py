"""The `review_compare` flow: each reviewer reads each change in a detached tree at its head."""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.review.scripted import (
    READ,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    read,
    unavailable,
    verified,
)
import workhorse_workflows
from workhorse_workflows.coder.review.compare import ReviewCompare

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., subprocess.CompletedProcess]

CODER = Path(workhorse_workflows.__file__).parent / "coder"


@pytest.fixture
def history(repo: Path, git: Git, write: Callable[[Path, str], Path]) -> dict[str, str]:
    """`repo` holds a base commit, a head commit that adds `main.go`, and a later commit that rewrites it."""
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    write(repo / "main.go", "package head\n")
    git(repo, "add", "main.go")
    git(repo, "commit", "-qm", "feat: head")
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    write(repo / "main.go", "package later\n")
    git(repo, "commit", "-qam", "feat: later")
    return {"base": base, "head": head}


@pytest.fixture
def kept(tmp_path: Path, repo: Path, history: dict[str, str]) -> Path:
    path = tmp_path / "kept.toml"
    path.write_text(
        f'[[change]]\nname = "one"\nrepo = "{repo}"\nbase = "{history["base"]}"\nhead = "{history["head"]}"\n\n'
        '[[change.known]]\npath = "main.go"\nline = 1\ndefect = "the package is wrong"\n',
        encoding="utf-8",
    )
    return path


def trees(repo: Path, git: Git) -> list[str]:
    return [
        line for line in git(repo, "worktree", "list", "--porcelain").stdout.splitlines() if line.startswith("worktree ")
    ]


def test_two_reviewers_on_claude_give_two_rows_and_the_trees_are_gone(
    repo: Path, kept: Path, history: dict[str, str], git: Git, env: Env, drive_as: Drive
) -> None:
    """The skill reviewer catches the known defect and the brief finds nothing, each reading the head's code."""
    seen: list[str] = []
    dirs: list[list[str]] = []

    def on_turn(stem: str) -> None:
        if stem == READ:
            root = Path(agent.args[-1]["repos"][0]["path"])
            seen.append((root / "main.go").read_text(encoding="utf-8"))
            dirs.append(list(agent.nodes[-1].add_dirs))

    agent = ScriptedAgent(
        {
            READ: [read(candidate("main.go:1")), read()],
            VERIFY: [verified(confirmed(1, "main.go:1"))],
        },
        on_turn=on_turn,
    )
    run_env = env()

    result = drive_as(ReviewCompare(kept=str(kept), reviewers=("claude-code-review", "stablemate-brief")), run_env, agent, cli="claude")

    assert [(r.change, r.reviewer, r.caught, r.known, r.status) for r in result.rows] == [
        ("one", "claude-code-review", 1, 1, "findings"),
        ("one", "stablemate-brief", 0, 1, "clean"),
    ], result.rows
    assert seen == ["package head\n", "package head\n"], seen
    root = run_env.writer.run_dir / "trees"
    assert dirs == [[str(root / "0-one")], [str(root / "1-one")]], dirs
    assert (repo / "main.go").read_text(encoding="utf-8") == "package later\n"
    assert trees(repo, git) == [f"worktree {repo.resolve()}"], trees(repo, git)
    assert not list(root.iterdir())
    run_dir = run_env.writer.run_dir
    table = (run_dir / "compare.md").read_text(encoding="utf-8")
    assert "claude-code-review: caught 1 of 1 known" in table, table
    assert "stablemate-brief: caught 0 of 1 known" in table, table
    data = json.loads((run_dir / "compare.json").read_text(encoding="utf-8"))
    assert [s["reviewer"] for s in data["summaries"]] == ["claude-code-review", "stablemate-brief"]


def test_the_reviewers_param_narrows_the_roster(
    kept: Path, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [read()]})

    result = drive_as(ReviewCompare(kept=str(kept), reviewers=("stablemate-brief",)), env(), agent, cli="claude")

    assert [r.reviewer for r in result.rows] == ["stablemate-brief"]
    assert agent.counts() == {READ: 1}


def test_a_kept_change_hands_its_reading_the_findings_it_repairs(
    kept: Path, env: Env, drive_as: Drive, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A kept repair is read as the dev flow reads one, with the findings it answers."""
    with kept.open("a", encoding="utf-8") as out:
        out.write(
            '\n[[change.repairs]]\nid = "story/review-1.1"\ntarget = "main.go:1"\n'
            'issue = "the package is named for the wrong layer"\nrepair = "rename it"\nanswer = "renamed"\n'
        )
    agent = ScriptedAgent({READ: [read()]})

    drive_as(ReviewCompare(kept=str(kept), reviewers=("stablemate-brief",)), env(), agent, cli="claude")

    repairs = agent.args[0]["repairs"]
    assert [r["issue"] for r in repairs] == ["the package is named for the wrong layer"], repairs
    rendered = _read_prompt(tmp_path, monkeypatch, repairs)
    assert "## What this change repairs" in rendered, rendered
    assert "the package is named for the wrong layer" in rendered
    assert "renamed" in rendered
    assert "## What this change repairs" not in _read_prompt(tmp_path, monkeypatch, [])


def _read_prompt(root: Path, monkeypatch: pytest.MonkeyPatch, repairs: list[dict[str, Any]]) -> str:
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("AGENT_CLI", "claude")
    (root / "repo-root" / ".git").mkdir(parents=True, exist_ok=True)
    context = {
        "_node_cwd": str(root / "repo-root"),
        "repos": [{"path": "/r", "base": "a", "head": "b", "dirty": False}],
        "repairs": repairs,
        "reviewer_kind": "brief",
        "has_story": False,
        "result_schema": "{}",
    }
    return render(Path("review/prompts/review-read.md"), context, CODER)


def test_an_unread_reading_is_a_row_marked_unread_and_the_run_goes_on(
    repo: Path, kept: Path, git: Git, env: Env, drive_as: Drive
) -> None:
    agent = ScriptedAgent({READ: [unavailable(), read()]})

    result = drive_as(ReviewCompare(kept=str(kept), reviewers=("claude-code-review", "stablemate-brief")), env(), agent, cli="claude")

    assert [(r.reviewer, r.status, r.caught) for r in result.rows] == [
        ("claude-code-review", "unread", 0),
        ("stablemate-brief", "clean", 0),
    ], result.rows
    assert trees(repo, git) == [f"worktree {repo.resolve()}"]


def test_an_unknown_reviewer_fails_before_any_reading(kept: Path, env: Env, drive_as: Drive) -> None:
    agent = ScriptedAgent({})

    with pytest.raises(WorkflowFailed, match="offers no reviewer 'nobody'"):
        drive_as(ReviewCompare(kept=str(kept), reviewers=("nobody",)), env(), agent, cli="claude")

    assert agent.calls == []


def test_a_change_whose_base_is_missing_is_an_unread_row_and_leaves_no_tree(
    repo: Path, tmp_path: Path, history: dict[str, str], git: Git, env: Env, drive_as: Drive
) -> None:
    path = tmp_path / "missing.toml"
    path.write_text(
        f'[[change]]\nname = "gone"\nrepo = "{repo}"\nbase = "{"f" * 40}"\nhead = "{history["head"]}"\n\n'
        '[[change.known]]\npath = "main.go"\nline = 1\ndefect = "d"\n',
        encoding="utf-8",
    )

    result = drive_as(
        ReviewCompare(kept=str(path), reviewers=("stablemate-brief",)), env(), ScriptedAgent({}), cli="claude"
    )

    assert [(r.change, r.status) for r in result.rows] == [("gone", "unread")]
    assert trees(repo, git) == [f"worktree {repo.resolve()}"]
