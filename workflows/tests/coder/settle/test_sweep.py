"""One settle pass over real branches, worktrees and local bare origins, with GitHub's answers scripted."""
from __future__ import annotations

import subprocess
from pathlib import Path

from _settled import Github
from _stacked import Git, _beat, _commit

from workhorse_workflows.coder.shared import delivery, stacking
from workhorse_workflows.coder.shared.branches import book_worktree
from workhorse_workflows.kit.worktrees import has_branch

A = "story/A"
B = "story/B"


def _gone(world, branch: str) -> None:
    for repo in (world.stack.api, world.stack.web, world.top):
        assert not has_branch(repo, branch), f"{branch} survives in {repo.name}"
    assert book_worktree(branch) is None
    assert delivery.read_record(world.stack.api, branch) is None


def test_a_squash_merged_delivery_leaves_no_branch_worktree_or_record_and_its_book_is_pushed(world, git: Git) -> None:
    trees = world.ship(A)
    world.trunk_moves("squashed.py")
    world.merged(A)

    top = world.top

    found = world.sweep()

    assert found.lines == {A: "landed and retired"}
    _gone(world, A)
    assert all(not tree.exists() for tree in trees.values())
    assert (top / "story-A-book.md").is_file()
    base = git(top, "symbolic-ref", "--short", "HEAD").stdout.strip()
    bare = Path(git(top, "remote", "get-url", "origin").stdout.strip())
    pushed = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", base], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert pushed == git(top, "rev-parse", base).stdout.strip()


def test_a_second_settle_changes_nothing(world, github: Github, git: Git) -> None:
    world.ship(A)
    world.ship(B, base=A)
    world.trunk_moves("squashed.py")
    world.merged(A)
    world.ci_came_back(world.sweep())
    refs = git(world.stack.api, "for-each-ref", "refs/heads").stdout
    pushes, edits = list(github.pushes), list(github.edits)

    again = world.sweep()

    assert again.lines == {B: "open"}
    assert again.pushed == [] or all(item.branch == B for item in again.pushed)
    assert git(world.stack.api, "for-each-ref", "refs/heads").stdout == refs
    assert github.pushes == pushes
    assert github.edits == edits


def test_a_parent_fix_reaches_the_child_with_only_the_childs_commits_past_the_parent(
    world, github: Github, git: Git
) -> None:
    world.ship(A)
    trees_b = world.ship(B, base=A)
    a_tree = next(
        Path(line.split(" ", 1)[1])
        for line in git(world.stack.api, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ") and Path(line.split(" ", 1)[1]).name.endswith("story-A")
    )
    _commit(git, a_tree, "rename.py")
    git(a_tree, "push", "-q", "origin", A)
    world.sync(A)
    before = world.tip("api", B)

    found = world.sweep()

    assert found.lines[B] == f"caught up on {A}"
    assert found.lines[A] == "open"
    assert git(world.stack.api, "rev-list", "--count", f"{A}..{B}").stdout.strip() == "1"
    assert (trees_b["api"] / "rename.py").is_file()
    assert github.origin_tip(world.stack.api, B) == world.tip("api", B)
    assert (world.stack.api.name, B, github.prs[(world.stack.api.name, B)].head.sha) not in github.pushes
    assert (world.stack.api.name, B, before) in github.pushes
    assert [(item.branch, item.repo) for item in found.pushed] == [(B, "api")]
    assert github.pushes and all(name != "web" for name, _, _ in github.pushes)


def test_a_merged_parent_moves_the_child_onto_trunk_and_retargets_its_pr_before_the_parent_branch_goes(
    world, github: Github, git: Git
) -> None:
    world.ship(A)
    world.ship(B, base=A)
    world.trunk_moves("squashed.py")
    world.merged(A)
    github.on_edit = lambda: has_branch(world.stack.api, A) and has_branch(world.stack.web, A)

    found = world.sweep()

    assert found.lines[A] == "landed and retired"
    assert found.lines[B] == "caught up on main"
    assert github.seen_at_edit and all(github.seen_at_edit)
    assert (world.stack.api.name, B, "main") in github.edits
    assert github.prs[(world.stack.api.name, B)].base.ref == "main"
    assert git(world.stack.api, "rev-list", "--count", f"main..{B}").stdout.strip() == "1"
    record = delivery.read_record(world.stack.api, B)
    assert record is not None and record.parent == ""
    assert not has_branch(world.stack.api, A)


def test_a_dirty_worktree_waits_and_so_does_its_child(world, git: Git) -> None:
    trees = world.ship(A)
    world.ship(B, base=A)
    world.trunk_moves("squashed.py")
    world.merged(A)
    (trees["web"] / "half-done.py").write_text("x\n", encoding="utf-8")

    found = world.sweep()

    assert found.lines[A] == "waiting: uncommitted files in web"
    assert found.lines[B] == f"waiting on {A}"
    assert has_branch(world.stack.api, A)
    assert has_branch(world.stack.web, A)
    assert trees["api"].is_dir()


def test_a_commit_github_lacks_holds_the_delivery(world, git: Git) -> None:
    trees = world.ship(A)
    _commit(git, trees["api"], "unpushed.py")

    found = world.sweep()

    assert found.lines[A] == "waiting: commits not on GitHub in api"


def test_a_live_run_holds_its_branch(world, tmp_path: Path) -> None:
    world.ship(A, run=str(tmp_path / "runs" / "coder-live"))
    _beat(tmp_path / "runs" / "coder-live", pid=1, age=5)

    found = world.sweep()

    assert found.lines[A] == "waiting: run coder-live is live on it"


def test_a_stopped_runs_uncommitted_files_hold_the_branch_but_its_own_launch_ignores_them(
    world, tmp_path: Path
) -> None:
    run = tmp_path / "runs" / "coder-old"
    trees = world.ship(A, run=str(run))
    _beat(run, pid=2**22, age=9999)
    (trees["api"] / "left.py").write_text("x\n", encoding="utf-8")

    held = world.sweep()
    own = world.sweep(own=(str(run),))

    assert held.lines[A] == "waiting: run coder-old left uncommitted files"
    assert own.lines[A] == "open"


def test_a_lease_refusal_reports_and_pushes_nothing(world, github: Github, git: Git) -> None:
    world.ship(A)
    world.ship(B, base=A)
    a_tree = next(
        Path(line.split(" ", 1)[1])
        for line in git(world.stack.api, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ") and Path(line.split(" ", 1)[1]).name.endswith("story-A")
    )
    _commit(git, a_tree, "rename.py")
    git(a_tree, "push", "-q", "origin", A)
    world.sync(A)
    github.prs[(world.stack.api.name, B)].head.sha = "0" * 40
    before = github.origin_tip(world.stack.api, B)

    found = world.sweep()

    assert found.lines[B] == "waiting: GitHub moved"
    assert github.origin_tip(world.stack.api, B) == before


def test_an_unreadable_repository_makes_every_delivery_in_it_unread_and_touches_nothing(
    world, github: Github
) -> None:
    world.ship(A)
    world.ship(B, base=A)
    world.trunk_moves("squashed.py")
    world.merged(A)
    github.unreachable.add("web")

    found = world.sweep()

    assert found.lines == {
        A: "unread: GitHub unreachable for web",
        B: "unread: GitHub unreachable for web",
    }
    assert has_branch(world.stack.api, A)
    assert github.pushes == [] and github.edits == []


def test_a_missing_token_and_a_refusal_read_as_unread(world, github: Github) -> None:
    world.ship(A)
    github.tokenless.add("api")
    github.refused.add("web")

    found = world.sweep()

    assert found.lines[A] == "unread: no GitHub token for api"


def test_a_branch_never_pushed_is_left_out_of_the_report(world, git: Git) -> None:
    world.cut(A)

    assert world.sweep().lines == {}


def test_a_delivery_closed_everywhere_loses_its_worktrees_and_keeps_its_branches(world, github: Github) -> None:
    trees = world.ship(A)
    for repo in world.repos.values():
        github.close(repo, A)

    found = world.sweep()

    assert found.lines[A] == "retired, closed"
    assert all(not tree.exists() for tree in trees.values())
    assert has_branch(world.stack.api, A)
    assert delivery.read_record(world.stack.api, A) is not None


def test_a_child_of_a_closed_parent_asks_and_pointing_it_at_main_replays_it(world, github: Github, git: Git) -> None:
    from workhorse_workflows.coder.settle import questions

    world.ship(A)
    world.ship(B, base=A)
    for repo in world.repos.values():
        github.close(repo, A)

    asked = world.sweep()

    assert asked.lines[B] == "asked: point at main or close?"
    (gate,) = asked.gates
    from workhorse.gates import apply_answer

    Path(gate).write_text(apply_answer(Path(gate).read_text(encoding="utf-8"), "point it at main"), encoding="utf-8")
    world.trunk_moves("later.py")

    done = world.sweep()

    assert done.lines[B] == "caught up on main"
    assert git(world.stack.api, "rev-list", "--count", f"main..{B}").stdout.strip() == "2"
    assert questions.open_gates("acme") == []


def test_a_delivery_merged_in_one_repository_and_closed_in_another_asks_whether_to_land_its_book(
    world, github: Github
) -> None:
    from workhorse.gates import apply_answer

    world.ship(A)
    world.trunk_moves("squashed.py")
    github.merge(world.stack.api, A)
    github.close(world.stack.web, A)

    asked = world.sweep()

    assert asked.lines[A] == "asked: land its book?"
    (gate,) = asked.gates
    Path(gate).write_text(apply_answer(Path(gate).read_text(encoding="utf-8"), "no, skip it"), encoding="utf-8")

    done = world.sweep()

    assert done.lines[A] == "retired"
    assert not has_branch(world.stack.api, A)
    assert not (world.top / "story-A-book.md").exists()


def test_a_delivery_merged_in_one_repository_reports_each_repository(world, github: Github) -> None:
    world.ship(A)
    github.merge(world.stack.api, A)

    found = world.sweep()

    assert found.lines[A] == "api merged, web open"
    assert has_branch(world.stack.api, A)


def test_a_book_older_than_its_code_is_warned_with_its_path(world, git: Git, monkeypatch) -> None:
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-01T00:00:00")
    trees = world.ship(A)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:00:00")
    _commit(git, trees["api"], "fix.py")
    git(trees["api"], "push", "-q", "origin", A)
    world.sync(A)

    found = world.sweep(raw=True)

    assert found.lines[A] == f"open, book older than code: {book_worktree(A)}"


def test_a_child_merged_into_its_parent_folds_its_book_into_the_parents(world, github: Github, git: Git) -> None:
    world.ship(A)
    world.ship(B, base=A)
    for repo in world.repos.values():
        github.merge(repo, B)
        github.prs[(repo.name, B)].base.ref = A

    found = world.sweep()

    assert found.lines[B] == "landed and retired"
    assert not has_branch(world.stack.api, B)
    assert (world.book(A) / "story-B-book.md").is_file()


def test_a_rebase_the_operator_started_makes_the_delivery_wait(world, git: Git, monkeypatch) -> None:
    trees = world.ship(A)
    _commit(git, trees["api"], "one.py", "a\n")
    git(trees["api"], "push", "-q", "origin", A)
    world.sync(A)
    monkeypatch.setenv("GIT_SEQUENCE_EDITOR", "sed -i 1s/pick/edit/")
    subprocess.run(["git", "-C", str(trees["api"]), "rebase", "-i", "HEAD~1"], capture_output=True, check=True)
    assert stacking.rebase_open(trees["api"])

    found = world.sweep()

    assert found.lines[A] == "waiting: rebase in progress in api"
