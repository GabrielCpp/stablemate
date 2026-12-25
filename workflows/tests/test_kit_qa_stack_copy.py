"""Tests for kit.qa.runner on a repo whose book declares its stack in `stack.yml`."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
import yaml

from _workspace import cut_run_worktrees, lay_out, run_git, write_book
from ostler import stack as ostler_stack
from ostler.environments import runtime
from ostler.qa import addresses, devices as qa_devices
from ostler.qa.outcome import QaOutcome

from workhorse_workflows.coder.qa.stack import stack_target
from workhorse_workflows.kit.qa import runner

LOG = logging.getLogger(__name__)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    (root / "agents.yml").write_text("book:\n  home: repo\n", encoding="utf-8")
    book = root / "services" / "web"
    (book / "ops").mkdir(parents=True)
    (book / "ops" / "web.yml.j2").write_text("image: nginx\n", encoding="utf-8")
    (book / "ops" / "stack.yml").write_text(yaml.safe_dump({"services": {
        "web": {"about": "the web app", "define": "web.yml.j2", "address": "web", "port": 80}}}),
        encoding="utf-8")
    return root


def test_a_command_against_the_copy_reads_the_copys_address_book(repo: Path) -> None:
    env = runner.stack_env(repo, near=str(repo / "services" / "web"), lease="story-1")
    assert env[addresses.LEASE_ENV] == "story-1"
    assert env[addresses.BOOK_ENV].endswith(f"acme-story-1/{runtime.ADDRESSES}")


def test_a_run_copy_is_released_and_the_shared_copy_stays(repo: Path) -> None:
    released = runner.release_copy(LOG, repo_dir=str(repo), lease="story-1")
    assert released is not None and released.ok
    assert runner.release_copy(LOG, repo_dir=str(repo)) is None


def test_bring_up_reports_the_copys_front_address(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ostler_stack, "lease_up", lambda *_args, **_kw: QaOutcome(
        True, "stack brought up and healthy at http://localhost:49200",
        {"entry_url": "http://localhost:49200"}))
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")
    assert (status.ready, status.entry_url) == ("yes", "http://localhost:49200")
    monkeypatch.setattr(ostler_stack, "lease_up", lambda *_args, **_kw: QaOutcome(False, "stack bring-up failed: x"))
    assert runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1").ready == "no"


def test_a_book_with_a_stack_file_brings_its_stack_copy_up(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    leased: list[str] = []

    def up(_root: Path, **kw: object) -> QaOutcome:
        leased.append(str(kw["lease"]))
        return QaOutcome(True, "stack brought up and healthy at http://localhost:49200",
                         {"entry_url": "http://localhost:49200"})

    monkeypatch.setattr(ostler_stack, "lease_up", up)
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")
    assert (status.ready, status.entry_url, leased) == ("yes", "http://localhost:49200", ["story-1"])


def _stack_beside(root: Path, *names: str) -> None:
    for name in names:
        stack = root / "services" / name / "ops" / "stack.yml"
        stack.parent.mkdir(parents=True, exist_ok=True)
        stack.write_text("services: {}\n", encoding="utf-8")


def test_the_one_named_service_with_a_stack_file_picks_its_book(tmp_path: Path) -> None:
    _stack_beside(tmp_path, "api")

    assert runner.story_near(tmp_path, ["api"]) == str(tmp_path / "services" / "api")


def test_a_namespaced_package_looks_for_the_stack_under_its_repository_folder(tmp_path: Path) -> None:
    stack = tmp_path / "services" / "acme" / "api" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text("services: {}\n", encoding="utf-8")

    assert runner.story_near(tmp_path, ["api"], "services.acme") == str(tmp_path / "services" / "acme" / "api")
    assert runner.story_near(tmp_path, ["api"]) == str(tmp_path / "services" / "acme" / "api")


def test_services_under_a_shared_repository_stack_file_pick_that_repository_folder(tmp_path: Path) -> None:
    stack = tmp_path / "services" / "acme" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text("services: {}\n", encoding="utf-8")

    assert runner.story_near(tmp_path, ["users", "cases"], "services.acme") == str(tmp_path / "services" / "acme")


def test_a_service_of_a_repository_that_keeps_its_book_picks_the_stack_shared_by_its_services(tmp_path: Path) -> None:
    (tmp_path / "services" / "events").mkdir(parents=True)
    stack = tmp_path / "services" / "stack" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text("services: {}\n", encoding="utf-8")

    assert runner.story_near(tmp_path, ["events"]) == str(tmp_path / "services")


def test_a_repo_qualified_service_picks_its_own_repository_stack(tmp_path: Path) -> None:
    stack = tmp_path / "services" / "web" / "discover" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text("services: {}\n", encoding="utf-8")

    assert runner.story_near(tmp_path, ["web/discover"], "services.api") == str(tmp_path / "services" / "web" / "discover")



def test_a_bare_service_name_resolves_inside_the_one_repo_folder_that_holds_it(tmp_path: Path) -> None:
    write_book(tmp_path, "acme/alert")
    write_book(tmp_path, "globex/mobile")

    assert runner._service_stack_dir(tmp_path, "services", "alert") == tmp_path / "services" / "acme" / "alert"


def test_a_bare_service_name_held_by_two_repo_folders_resolves_to_none(tmp_path: Path) -> None:
    write_book(tmp_path, "acme/alert")
    write_book(tmp_path, "globex/alert")

    assert runner._service_stack_dir(tmp_path, "services", "alert") is None


def test_two_named_services_with_stack_files_pick_no_book(tmp_path: Path) -> None:
    _stack_beside(tmp_path, "api", "web")

    assert runner.story_near(tmp_path, ["api", "web"]) == ""


def test_no_named_service_picks_no_book(tmp_path: Path) -> None:
    _stack_beside(tmp_path, "api")

    assert runner.story_near(tmp_path, []) == ""


def test_a_named_service_without_a_stack_file_picks_no_book(tmp_path: Path) -> None:
    (tmp_path / "services" / "api").mkdir(parents=True)
    (tmp_path / "services" / "api" / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")

    assert runner.story_near(tmp_path, ["api"]) == ""


def test_no_stack_file_is_unneeded_not_a_runbook_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    (root / "services" / "api").mkdir(parents=True)
    (root / "services" / "api" / "service.py").write_text("SERVICE = 1\n", encoding="utf-8")

    status = runner.ensure_stack(LOG, repo_dir=str(root), lease="story-1")

    assert status.ready == "unneeded", status
    assert "stack/stack.yml" in status.notes


def test_in_a_workspace_the_stack_target_is_the_artifacts_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    laid = lay_out(tmp_path, run_git)
    config = tmp_path / "home-config.toml"
    config.write_text(f'[workspaces]\nacme = ["{laid.api}", "{laid.web}"]\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(config))
    for stack in (laid.artifacts / "services" / "api" / "api" / "ops" / "stack.yml", laid.api / "services" / "api" / "ops" / "stack.yml"):
        stack.parent.mkdir(parents=True)
        stack.write_text(yaml.safe_dump({"services": {}}), encoding="utf-8")

    target = stack_target(LOG, "S", "l", repo_dir=str(laid.api), services=["api"])

    assert target.copies[0].near == str(laid.artifacts / "services" / "api" / "api")


def _name_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    laid = lay_out(tmp_path, run_git)
    config = tmp_path / "home-config.toml"
    config.write_text(f'[workspaces]\nacme = ["{laid.api}", "{laid.web}"]\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(config))
    return laid, cut_run_worktrees(laid, tmp_path / "trees", "run/coder-t", run_git)


def test_in_a_worktree_run_the_stack_is_read_from_the_artifacts_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    laid, trees = _name_workspace(tmp_path, monkeypatch)
    stack = trees.artifacts / "services" / "api" / "api" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text(yaml.safe_dump({"services": {}}), encoding="utf-8")

    target = stack_target(LOG, "S", "l", repo_dir=str(trees.api), services=["api"])

    assert target.copies[0].near == str(trees.artifacts / "services" / "api" / "api")


def test_the_stack_is_rendered_with_the_code_checkout(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def up(_root: Path, **kw: object) -> QaOutcome:
        seen["up"] = kw["code"]
        return QaOutcome(True, "stack brought up and healthy at http://localhost:49200", {})

    def devices(_root: object, **kw: object) -> list[dict[str, object]]:
        seen["devices"] = kw["code"]
        return []

    monkeypatch.setattr(ostler_stack, "lease_up", up)
    monkeypatch.setattr(qa_devices, "bring_up_book_devices", devices)
    runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")

    assert seen == {"up": repo.resolve(), "devices": repo.resolve()}


def test_the_copy_is_released_and_its_environment_read_with_the_code_checkout(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def down(_root: Path, **kw: object) -> QaOutcome:
        seen["down"] = kw["code"]
        return QaOutcome(True, "stack torn down", {})

    def run_env(_root: Path, *_args: object, **kw: object) -> dict[str, str]:
        seen["env"] = kw["code"]
        return {}

    monkeypatch.setattr(ostler_stack, "lease_down", down)
    monkeypatch.setattr(ostler_stack, "run_env", run_env)
    runner.release_copy(LOG, repo_dir=str(repo), lease="story-1")
    runner.stack_env(repo, lease="story-1", repo_dir=str(repo))

    assert seen == {"down": repo.resolve(), "env": repo.resolve()}


def test_the_holder_of_a_copy_is_named_and_released_with_the_code_checkout(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def hold(_root: Path, _lease: str, _pid: int, code: Path | None = None) -> bool:
        seen["hold"] = code
        return True

    def down(_root: Path, *, code: Path | None = None, **_kw: object) -> None:
        seen["release"] = code

    monkeypatch.setattr(ostler_stack, "hold", hold)
    monkeypatch.setattr(ostler_stack, "lease_down", down)
    monkeypatch.setattr(ostler_stack, "books_near", lambda *_a, **_k: ["acme"])
    runner.hold_copy(str(repo), "story-1")
    runner.release_copy(LOG, str(repo), lease="story-1")

    assert seen == {"hold": repo.resolve(), "release": repo.resolve()}


def test_hold_copy_requires_live_containers_and_stackless_services_stay_unneeded(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ostler_stack, "hold", lambda *_a, **_k: True)
    monkeypatch.setattr(ostler_stack, "is_up", lambda *_a, **_k: False)
    assert runner.hold_copy(str(repo), "story-1") is False

    monkeypatch.setattr(ostler_stack, "is_up", lambda *_a, **_k: True)
    assert runner.hold_copy(str(repo), "story-1") is True

    monkeypatch.setattr(ostler_stack, "story_stacks", lambda *_a, **_k: [])
    status = runner.ensure_stack(LOG, repo_dir=str(repo), near="", lease="story-1", services=["app"])
    assert status.ready == "unneeded"
    assert runner.stack_env(repo, near="", lease="story-1", repo_dir=str(repo), services=["app"]) == {}
    assert runner.release_copy(LOG, repo_dir=str(repo), near="", lease="story-1", services=["app"]) is None
