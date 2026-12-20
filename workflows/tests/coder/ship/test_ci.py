from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from workhorse_workflows.coder.ship import ci as ci_module


class _FakeRepo:
    def __init__(
        self,
        *,
        pr_shas: list[str],
        remote_branch_sha: str,
        branch: str = "epic/demo",
    ) -> None:
        self.owner = SimpleNamespace(login="acme")
        self._pr_shas = list(pr_shas)
        self._remote_branch_sha = remote_branch_sha
        self._branch = branch
        self.get_branch_calls: list[str] = []
        self.polled_head_shas: list[str] = []

    def get_pulls(self, state: str = "open", head: str = ""):
        del state, head
        sha = self._pr_shas.pop(0) if len(self._pr_shas) > 1 else self._pr_shas[0]
        return [SimpleNamespace(head=SimpleNamespace(sha=sha, ref=self._branch))]

    def get_branch(self, branch: str):
        self.get_branch_calls.append(branch)
        return SimpleNamespace(commit=SimpleNamespace(sha=self._remote_branch_sha))

    def get_workflow_runs(self, head_sha: str):
        self.polled_head_shas.append(head_sha)
        return [SimpleNamespace(name="ci", id=1, status="completed", conclusion="success")]


def _wire_repo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: _FakeRepo,
    *,
    local_sha: str | None,
) -> None:
    monkeypatch.setattr(ci_module, "resolve_github_token", lambda _root: "token")
    monkeypatch.setattr(ci_module, "origin_url", lambda _root: "https://github.com/acme/demo.git")
    monkeypatch.setattr(ci_module, "resolve_repo", lambda _root, _token: (repo, "acme/demo"))
    monkeypatch.setattr(ci_module, "branch_exists", lambda _root, _branch: local_sha is not None)
    monkeypatch.setattr(
        ci_module,
        "head_sha",
        lambda _root, _ref="HEAD": local_sha or "",
    )
    now = [0.0]
    monkeypatch.setattr(ci_module.time, "monotonic", lambda: now[0])

    def fake_sleep(seconds: float) -> None:
        del seconds
        now[0] += 10.0

    monkeypatch.setattr(ci_module.time, "sleep", fake_sleep)


def test_poll_pr_checks_polls_directly_when_pr_matches_local_head(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _FakeRepo(pr_shas=["sha-head"], remote_branch_sha="sha-head")
    _wire_repo(monkeypatch, tmp_path, repo, local_sha="sha-head")

    result = ci_module.poll_pr_checks(
        logging.getLogger("test"), str(tmp_path), "epic/demo", poll_interval=0
    )

    assert result.status == "passed"
    assert repo.get_branch_calls == []
    assert repo.polled_head_shas == ["sha-head"]


def test_poll_pr_checks_waits_for_pr_head_to_sync_with_pushed_branch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _FakeRepo(pr_shas=["sha-old", "sha-old", "sha-new"], remote_branch_sha="sha-new")
    _wire_repo(monkeypatch, tmp_path, repo, local_sha="sha-new")

    result = ci_module.poll_pr_checks(
        logging.getLogger("test"), str(tmp_path), "epic/demo", poll_interval=0
    )

    assert result.status == "passed"
    assert repo.get_branch_calls == ["epic/demo"]
    assert repo.polled_head_shas == ["sha-new"]


def test_poll_pr_checks_falls_back_to_pushed_sha_when_pr_head_sync_times_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _FakeRepo(pr_shas=["sha-old"], remote_branch_sha="sha-new")
    _wire_repo(monkeypatch, tmp_path, repo, local_sha="sha-new")

    result = ci_module.poll_pr_checks(
        logging.getLogger("test"), str(tmp_path), "epic/demo", poll_interval=0
    )

    assert result.status == "passed"
    assert repo.get_branch_calls == ["epic/demo"]
    assert repo.polled_head_shas == ["sha-new"]


def test_poll_pr_checks_polls_remote_pr_head_when_local_branch_is_unpushed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _FakeRepo(pr_shas=["sha-remote"], remote_branch_sha="sha-remote")
    _wire_repo(monkeypatch, tmp_path, repo, local_sha="sha-local-unpushed")

    result = ci_module.poll_pr_checks(
        logging.getLogger("test"), str(tmp_path), "epic/demo", poll_interval=0
    )

    assert result.status == "passed"
    assert repo.get_branch_calls == ["epic/demo"]
    assert repo.polled_head_shas == ["sha-remote"]


def test_poll_pr_checks_polls_pr_head_when_branch_is_missing_locally(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _FakeRepo(pr_shas=["sha-remote"], remote_branch_sha="sha-remote")
    _wire_repo(monkeypatch, tmp_path, repo, local_sha=None)

    result = ci_module.poll_pr_checks(
        logging.getLogger("test"), str(tmp_path), "epic/demo", poll_interval=0
    )

    assert result.status == "passed"
    assert repo.get_branch_calls == []
    assert repo.polled_head_shas == ["sha-remote"]
