"""Tests for kit.credentials: the GitHub token comes from the saddlebag secret agents.yml names, else the gh login."""
from __future__ import annotations

import pytest
from saddlebag import SecretUnavailable
from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.kit import credentials
from workhorse_workflows.kit.credentials import github_token


def _manifest(root, body: str) -> None:
    (root / "agents.yml").write_text(body)


def test_the_token_comes_from_the_saddlebag_secret_agents_yml_names(tmp_path, monkeypatch):
    _manifest(tmp_path, "workflow:\n  githubTokenSecret: github-token\n")
    asked: list[str] = []

    def fake(name: str, field: str = "password") -> str:
        asked.append(name)
        return "stored-token"

    monkeypatch.setattr(credentials, "secret_value", fake)

    assert github_token(tmp_path) == "stored-token"
    assert asked == ["github-token"]


@pytest.mark.parametrize("body", ["", "workflow:\n  prompts: {}\n"])
def test_with_no_secret_configured_the_token_is_the_gh_login_not_the_environment(tmp_path, monkeypatch, body):
    _manifest(tmp_path, body)
    monkeypatch.setenv("GH_TOKEN", "ambient-token")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")
    monkeypatch.setattr(credentials, "secret_value", lambda *a, **k: pytest.fail("saddlebag must not be asked"))
    monkeypatch.setattr(credentials, "gh_login_token", lambda: "gh-login-token")

    assert github_token(tmp_path) == "gh-login-token"


def test_a_configured_secret_wins_over_the_gh_login(tmp_path, monkeypatch):
    _manifest(tmp_path, "workflow:\n  githubTokenSecret: github-token\n")
    monkeypatch.setattr(credentials, "secret_value", lambda *a, **k: "stored-token")
    monkeypatch.setattr(credentials, "gh_login_token", lambda: pytest.fail("gh must not be asked"))

    assert github_token(tmp_path) == "stored-token"


def test_gh_login_token_is_empty_when_gh_is_missing_or_logged_out(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(credentials.subprocess, "run", missing)
    assert credentials.gh_login_token() == ""

    out = credentials.subprocess.CompletedProcess(["gh"], 1, stdout="", stderr="not logged in")
    monkeypatch.setattr(credentials.subprocess, "run", lambda *a, **k: out)
    assert credentials.gh_login_token() == ""

    ok = credentials.subprocess.CompletedProcess(["gh"], 0, stdout="gho_x\n", stderr="")
    monkeypatch.setattr(credentials.subprocess, "run", lambda *a, **k: ok)
    assert credentials.gh_login_token() == "gho_x"


def test_a_configured_secret_saddlebag_cannot_produce_fails_the_run_with_its_text(tmp_path, monkeypatch):
    _manifest(tmp_path, "workflow:\n  githubTokenSecret: github-token\n")

    def refuse(name: str, field: str = "password") -> str:
        raise SecretUnavailable("no such secret: github-token")

    monkeypatch.setattr(credentials, "secret_value", refuse)

    with pytest.raises(WorkflowFailed, match="no such secret: github-token"):
        github_token(tmp_path)


def test_a_manifest_that_fails_validation_stops_the_token_lookup_instead_of_using_a_fallback(tmp_path):
    """A broken manifest once read as absent, so a repo's own token setting was dropped for a fallback."""
    _manifest(tmp_path, "workflow:\n  githubTokenSecret: [not, a, name]\n")

    with pytest.raises(ConfigError, match="workflow.githubTokenSecret"):
        github_token(tmp_path)


def test_a_manifest_that_still_says_github_token_env_stops_the_token_lookup(tmp_path):
    _manifest(tmp_path, "workflow:\n  githubTokenEnv: GH_TOKEN\n")

    with pytest.raises(ConfigError, match="workflow.githubTokenEnv is gone"):
        github_token(tmp_path)
