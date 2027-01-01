"""Story Line health gate, unconditional Join args, and pause -> amend-gate -> reconcile -> pick without looping."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _epics import epics_root
from _milestones import write_launch_milestone
from coder.story_line.stubs import EPIC, MILESTONE, STORY_MD, _Agent, _Sub, story_id
from workhorse.gates import apply_answer
from workhorse.pyflow import WorkflowFailed, park as pyflow_park
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.qa.health import BookHealth
from workhorse_workflows.coder.story_line import Coder, story_line as coder_main
from workhorse_workflows.coder.story_line.reconcile import (
    AMEND_GATE_FILE,
    PAUSE_HANDLED_FILE,
    _sync_artifacts_and_book,
    should_pause,
)
from workhorse_workflows.coder.work_item import work as listing


def _override_health(
    monkeypatch: pytest.MonkeyPatch,
    replies: list[BookHealth],
) -> list[str]:
    calls: list[str] = []

    def fake_health(logger: Any, run_dir: str = "", services: list[str] | None = None, repo_dir: str = "", workspace: str = "") -> BookHealth:
        calls.append(run_dir)
        return replies.pop(0) if len(replies) > 1 else replies[0]

    setattr(fake_health, NODE_ATTR, replace(node_spec(coder_main.check_book_health), fn=fake_health))
    monkeypatch.setattr(coder_main, "check_book_health", fake_health)
    return calls


def test_health_state_parks_on_broken_core_spine_and_proceeds_once_green(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    health_calls = _override_health(
        monkeypatch,
        [BookHealth(healthy=False, problems=["U0SignIn failed on S_0"]), BookHealth(healthy=True, checked=["api: U0SignIn"])],
    )
    gates_seen: list[str] = []

    def answer_health(path: Path, **_kwargs: Any) -> None:
        assert path.name == "book-health.md"
        text = path.read_text(encoding="utf-8")
        gates_seen.append(text)
        path.write_text(apply_answer(text, "fixed base stack"), encoding="utf-8")

    with patch.object(pyflow_park, "wait_for_answer", answer_health):
        result = drive_flow(Coder(), env(), _Agent())

    assert result.status == "skipped"
    assert len(gates_seen) == 1 and "U0SignIn failed on S_0" in gates_seen[0]
    assert len(health_calls) == 2
    assert sub.calls == ["Dev", "Qa", "Review"]


@pytest.mark.parametrize(
    ("kwargs", "want_always_play", "want_milestone"),
    [
        ({}, True, MILESTONE),
        ({"mode": "epic", "epic": EPIC}, True, ""),
        ({"mode": "story", "story": "STORY-1"}, False, ""),
    ],
)
def test_story_line_passes_always_play_and_milestone_to_join(
    kwargs: dict[str, Any],
    want_always_play: bool,
    want_milestone: str,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(**kwargs), env(), _Agent())

    assert len(sub.join_seen) == 1
    assert sub.join_seen[0].always_play is want_always_play
    assert sub.join_seen[0].milestone == want_milestone


def test_pause_parks_once_reconciles_amended_worklist_preserving_done_and_never_loops(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic(count=2)
    sub = _Sub(repo).install(monkeypatch)
    run_env = env()
    gates_seen: list[str] = []

    def amend_during_gate(path: Path, **_kwargs: Any) -> None:
        assert path.name == AMEND_GATE_FILE
        text = path.read_text(encoding="utf-8")
        gates_seen.append(text)
        # Simulate Story 1 already DONE before amendment, drop pending STORY-2, and add STORY-3!
        board = listing.worklist(run_env.writer.run_dir)
        listing.move(board, ["STORY-1"], listing.DONE, kind=listing.STORY, by="standing")
        write(
            epics_root() / EPIC / "epic.md",
            f"---\nid: {EPIC}\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n"
            f"### STORY-1\n\n- title: Story STORY-1\n- id: {story_id('STORY-1')}\n\n"
            f"### STORY-3\n\n- title: Story STORY-3\n- id: {story_id('STORY-3')}\n",
        )
        write(
            epics_root() / EPIC / "stories" / "STORY-3" / "story.md",
            STORY_MD.format(id=story_id("STORY-3"), title="Story STORY-3", status="Not started", services=""),
        )
        write_launch_milestone(repo, EPIC)
        path.write_text(apply_answer(text, "amended milestone"), encoding="utf-8")

    with patch.object(pyflow_park, "wait_for_answer", amend_during_gate):
        result = drive_flow(Coder(pause="true"), run_env, _Agent())

    assert result.status == "skipped"
    assert len(gates_seen) == 1, "pause=True must park exactly once and never infinite-loop"
    marker = run_env.writer.run_dir / PAUSE_HANDLED_FILE
    assert marker.read_text(encoding="utf-8").strip() == "true"
    assert should_pause(run_env.writer.run_dir, True) is False
    assert should_pause(run_env.writer.run_dir, "amend-2") is True

    # STORY-1 was preserved as DONE (never rebuilt), obsolete STORY-2 was dropped, STORY-3 was built and completed!
    built = [call.work.item.id for call in sub.calls_to("Dev")]
    assert built == ["STORY-3"], built
    final_items = {it.id: it.status for it in listing.worklist(run_env.writer.run_dir).items(listing.STORY)}
    assert final_items == {"STORY-1": listing.DONE, "STORY-3": listing.DONE}


def test_reconcile_sync_fast_forwards_artifacts_trunk_and_rebases_book_worktree(
    tmp_path: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import logging

    from _workspace import cut_run_worktrees, lay_out

    ws = lay_out(tmp_path, git)
    bare = tmp_path / "artifacts-origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    git(ws.artifacts, "remote", "add", "origin", str(bare))
    git(ws.artifacts, "push", "-q", "origin", "main")
    trees = cut_run_worktrees(ws, tmp_path / "trees", "milestone/MS-0001", git)
    write(trees.artifacts / "branch-note.md", "branch commit\n")
    git(trees.artifacts, "add", "branch-note.md")
    git(trees.artifacts, "commit", "-qm", "book branch work")

    # Simulate another machine pushing an amended milestone onto origin/main
    other = tmp_path / "other-artifacts"
    subprocess.run(["git", "clone", "-q", str(bare), str(other)], check=True)
    write(other / "amended.md", "amended on remote\n")
    git(other, "add", "amended.md")
    git(other, "commit", "-qm", "amend milestone on remote")
    git(other, "push", "-q", "origin", "main")
    remote_tip = git(other, "rev-parse", "HEAD").stdout.strip()

    _sync_artifacts_and_book(logging.getLogger("test"), "milestone/MS-0001")

    assert git(ws.artifacts, "rev-parse", "HEAD").stdout.strip() == remote_tip
    assert (ws.artifacts / "amended.md").is_file()
    assert (trees.artifacts / "amended.md").is_file()
    assert (trees.artifacts / "branch-note.md").is_file()
    assert git(trees.artifacts, "merge-base", "--is-ancestor", remote_tip, "HEAD").returncode == 0


def test_reconcile_sync_refuses_diverged_local_trunk_without_losing_commit(
    tmp_path: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
) -> None:
    import logging

    from _workspace import lay_out

    ws = lay_out(tmp_path, git)
    bare = tmp_path / "artifacts-origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    git(ws.artifacts, "remote", "add", "origin", str(bare))
    git(ws.artifacts, "push", "-q", "origin", "main")

    # Local unpushed commit on main, then checkout a different branch so current_branch(top) != trunk
    write(ws.artifacts / "local-only.md", "keep me\n")
    git(ws.artifacts, "add", "local-only.md")
    git(ws.artifacts, "commit", "-qm", "unpushed local trunk commit")
    local_tip = git(ws.artifacts, "rev-parse", "main").stdout.strip()
    git(ws.artifacts, "checkout", "-qb", "side-branch")

    # Divergent commit pushed to origin/main from another clone
    other = tmp_path / "other-artifacts"
    subprocess.run(["git", "clone", "-q", str(bare), str(other)], check=True)
    write(other / "remote-only.md", "from remote\n")
    git(other, "add", "remote-only.md")
    git(other, "commit", "-qm", "diverged remote commit")
    git(other, "push", "-q", "origin", "main")

    with pytest.raises(WorkflowFailed, match="cannot fast-forward"):
        _sync_artifacts_and_book(logging.getLogger("test"), "")

    assert git(ws.artifacts, "rev-parse", "main").stdout.strip() == local_tip


