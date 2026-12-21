"""The PR a stacked branch opens: its base, the catch-up before the push and the stack link."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from _stacked import CHILD, PARENT, Git, Hub, _commit, _open, _parent
from _workspace import Workspace

from workhorse_workflows.coder.ship import branch as pr
from workhorse_workflows.coder.run_branch import branch as branches, record as delivery
from workhorse_workflows.kit.worktrees import worktree_path


class Delivery:
    """What `open_run_prs` pushed and linked, with GitHub and `gh` replaced."""

    def __init__(self) -> None:
        self.bases: dict[str, str] = {}
        self.links: list[tuple[str, ...]] = []
        self.link_error: OSError | None = None


@pytest.fixture
def delivered(monkeypatch: pytest.MonkeyPatch) -> Delivery:
    found = Delivery()

    def push(_logger, path, _branch, base, _title, _body, _token):
        found.bases[Path(path).name] = base
        return "opened", f"https://example.com/{Path(path).name}/pull/1"

    def link(argv, cwd=None, **_kwargs):
        if found.link_error is not None:
            raise found.link_error
        found.links.append((Path(str(cwd)).name, *argv))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(pr, "_push_and_pr", push)
    monkeypatch.setattr(pr, "resolve_github_token", lambda _path: "token")
    monkeypatch.setattr(pr, "run_tool", link)
    return found


def _stacked_run(logger: logging.Logger, stack: Workspace, git: Git, hub: Hub) -> str:
    pushed, _ = _parent(git, stack.api, hub)
    opened = _open(logger, stack, base=PARENT)
    branches.branch_code_repos(
        logger,
        branch=CHILD,
        repo_dir=str(stack.api),
        workspace="acme",
        base_branch=PARENT,
    )
    _commit(git, Path(opened.worktree), "child-api.py")
    _commit(git, worktree_path(stack.web, CHILD), "child-web.py")
    return pushed


def _deliver(logger: logging.Logger, stack: Workspace) -> Any:
    return pr.open_run_prs(logger, CHILD, "main", repo_dir=str(stack.api), workspace="acme", run_id="r1")


def test_a_stacked_pr_targets_the_parent_where_it_has_a_pr_and_trunk_elsewhere(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub, delivered: Delivery
) -> None:
    _stacked_run(logger, stack, git, hub)

    out = _deliver(logger, stack)

    assert out.status == "opened"
    assert delivered.bases == {stack.api.name: PARENT, stack.web.name: "main"}
    assert delivered.links == [(stack.api.name, "gh", "stack", "link", PARENT, CHILD)]


def test_a_missing_stack_extension_is_a_warning_and_the_prs_stand(
    stack: Workspace,
    logger: logging.Logger,
    git: Git,
    hub: Hub,
    delivered: Delivery,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _stacked_run(logger, stack, git, hub)
    delivered.link_error = FileNotFoundError("gh")

    with caplog.at_level(logging.WARNING):
        out = _deliver(logger, stack)

    assert out.status == "opened"
    assert len(out.pr_urls) == 2
    assert "not shown as a stack" in caplog.text


def test_deliver_catches_the_branch_up_with_the_parents_pr_head_before_it_pushes(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub, delivered: Delivery
) -> None:
    pushed = _stacked_run(logger, stack, git, hub)
    git(stack.api, "checkout", "-q", PARENT)
    git(stack.api, "reset", "-q", "--hard", pushed)
    fixed = _commit(git, stack.api, "review-fix.py")
    git(stack.api, "push", "-q", "origin", PARENT)
    git(stack.api, "checkout", "-q", "main")
    hub.open(stack.api, PARENT, fixed)

    _deliver(logger, stack)

    assert git(stack.api, "rev-list", "--count", f"{fixed}..{CHILD}").stdout.strip() == "1"
    assert git(stack.api, "merge-base", fixed, CHILD).stdout.strip() == fixed
    record = delivery.read_record(stack.api, CHILD)
    assert record is not None
    assert (record.parent, record.fork) == (PARENT, fixed)


def test_deliver_moves_a_branch_whose_parent_merged_during_the_run_onto_trunk(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub, delivered: Delivery
) -> None:
    _stacked_run(logger, stack, git, hub)
    hub.close(stack.api, PARENT)
    merged = _commit(git, stack.api, "squashed.py")

    _deliver(logger, stack)

    assert delivered.bases[stack.api.name] == "main"
    assert git(stack.api, "merge-base", "main", CHILD).stdout.strip() == merged
    assert delivered.links == []


def test_an_existing_pr_with_another_base_is_edited_to_the_rule_and_a_new_one_is_made_on_it(
    stack: Workspace,
    logger: logging.Logger,
    git: Git,
    hub: Hub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[str] = []
    bodies: list[str] = []
    gh = SimpleNamespace(
        create_pull=lambda *, base, head, title, body: created.append(base) or bodies.append(body) or SimpleNamespace(html_url="u")
    )
    monkeypatch.setattr(pr, "resolve_repo", lambda path, token=None: (gh, "o/r"))
    monkeypatch.setattr(pr, "push_branch", lambda *args, **kwargs: True)
    monkeypatch.setattr(pr, "find_open_pr", lambda _gh, branch: hub.prs.get((stack.api.name, branch)))
    hub.open(stack.api, CHILD, "sha", base="main")

    kept = pr._push_and_pr(logger, stack.api, CHILD, PARENT, "t", "read twice", "token")

    assert kept == ("exists", f"https://example.com/{stack.api.name}/{CHILD}")
    assert hub.edits == [(CHILD, PARENT)]
    assert len(hub.bodies) == 1, hub.bodies
    hub.close(stack.api, CHILD)

    assert pr._push_and_pr(logger, stack.api, CHILD, PARENT, "t", "read twice", "token") == (
        "opened",
        "u",
    )
    assert created == [PARENT]
    assert bodies[0].splitlines()[1] == "read twice" and pr.PR_BODY in bodies[0], bodies


def test_a_new_proof_replaces_the_old_one_and_keeps_the_words_a_person_wrote(
    stack: Workspace, logger: logging.Logger, hub: Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pr, "resolve_repo", lambda path, token=None: (SimpleNamespace(), "o/r"))
    monkeypatch.setattr(pr, "push_branch", lambda *args, **kwargs: True)
    monkeypatch.setattr(pr, "find_open_pr", lambda _gh, branch: hub.prs.get((stack.api.name, branch)))
    opened = hub.open(stack.api, CHILD, "sha", base="main")
    opened.body = "a person's words"

    for proof in ("read once", "read twice", "read twice"):
        pr._push_and_pr(logger, stack.api, CHILD, "main", "t", proof, "token")

    assert "read twice" in opened.body and "read once" not in opened.body, opened.body
    assert opened.body.endswith("a person's words"), opened.body
    assert len(hub.bodies) == 2, hub.bodies
