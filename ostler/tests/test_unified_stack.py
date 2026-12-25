"""Tests for the unified `ostler.stack` owner across Format 0 and Format 1 stacks."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from ostler import stack as unified_stack
from ostler import stack_v1
from ostler.environments import runtime
from ostler.qa import addresses
from ostler.servicebook import stamping
from ostler.servicebook.stack import Stack


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _mixed_artifacts(tmp_path: Path) -> Path:
    root = tmp_path / "artifacts"
    return _write(root, {
        ".ostler/config.toml": '[book]\nhome = "artifacts"\nnamespaced = true\n',
        "services/globex/api/ops/stack.yml": (
            "services:\n"
            "  api:\n"
            "    about: legacy api\n"
            "    define: services/api.yml.j2\n"
            "    address: api\n"
            "    port: 8080\n"
        ),
        "services/globex/api/ops/services/api.yml.j2": "image: python:3.12-slim\n",
        "services/acme/shared/__init__.py": "format = 1\n",
        "services/acme/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web app.', entries=(Entry('web', 'http', address='web'),))\n"
        ),
        "services/acme/stack/stack.yml": (
            "generates: [db-pass]\n"
            "seeds:\n"
            "  bootstrap:\n"
            "    why: creates initial tenant row\n"
            "services:\n"
            "  db:\n"
            "    about: local database\n"
            "  web:\n"
            "    about: web server\n"
            "    needs: [db]\n"
            "    address: web\n"
            "  cli:\n"
            "    about: one-shot tool\n"
            "    program: true\n"
        ),
        "services/acme/stack/services/db.yml.j2": (
            "image: postgres:16\n"
            "environment:\n"
            '  PASS: "{{ secret[\'db-pass\'] }}"\n'
        ),
        "services/acme/stack/services/web.yml.j2": (
            "image: nginx:alpine\n"
            "environment:\n"
            '  PORT: "{{ port }}"\n'
        ),
        "services/acme/stack/services/cli.yml.j2": "image: alpine:3.20\n",
    })


def test_mixed_format0_and_format1_check_and_ls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mixed_artifacts(tmp_path)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))

    outcome = unified_stack.check(root)
    assert outcome.ok, outcome.message
    assert sorted(outcome.data["books"]) == ["acme", "api"]
    assert "acme:web" in outcome.data["services"]
    assert "acme:cli" in outcome.data["services"]
    assert "api:api" in outcome.data["services"]

    scoped = unified_stack.check(root, code=root / "services" / "globex")
    assert scoped.ok, scoped.message
    assert scoped.data["books"] == ["api"]

    listed = unified_stack.ls(root)
    assert listed.ok, listed.message
    assert "acme (format 1)" in listed.message
    assert "api:api" in listed.message


def test_v1_stack_check_catches_schema_and_template_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "bad", {
        "services/acme/stack/stack.yml": (
            "generates: [tok]\n"
            "unknown_top: true\n"
            "seeds:\n"
            "  empty_why:\n"
            "    about: missing why\n"
            "services:\n"
            "  web:\n"
            "    about: web\n"
            "    needs: [missing_dep]\n"
        ),
    })
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))

    outcome = unified_stack.check(root)
    assert not outcome.ok
    assert "unknown_top" in outcome.message
    assert "non-empty `why`" in outcome.message
    assert "unknown service `missing_dep`" in outcome.message
    assert "missing template" in outcome.message


def test_v1_leased_up_address_hold_and_down(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    root = _mixed_artifacts(tmp_path)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))
    near_str = unified_stack.story_near(root, ["web"], package="services.acme")
    assert near_str == str(root / "services" / "acme")
    near = Path(near_str)
    assert unified_stack.books_near(root, near) == ["acme"]

    env = unified_stack.run_env(root, lease="story-42", near=near, holder=12345)
    assert env is not None
    assert env[addresses.LEASE_ENV] == "story-42"
    assert env[addresses.BOOK_ENV].endswith("addresses.json")

    def fake_up(self: Stack, *, wait_seconds: int = 120, refresh: bool = False) -> None:
        self.copy.mkdir(parents=True, exist_ok=True)
        self.state = {
            "project": self.project_name or f"{self.repository}-fake",
            "secrets": {"db-pass": "generated"},
            "ports": {"db": 15432, "web": 18080, "cli": 18081, "gate": 19000},
            "wait_seconds": wait_seconds,
        }
        (self.copy / "state.json").write_text(
            '{"project": "' + str(self.state["project"]) + '", "ports": {"web": 18080}}',
            encoding="utf-8",
        )

    def fake_down(copy: Any, *, keep_data: bool = False) -> Any:
        runtime.remove(copy)
        return unified_stack.commands.EnvOutcome(True, f"tore {copy.name} down", {"ok": True, "copy": copy.name})

    monkeypatch.setattr(Stack, "up", fake_up)
    monkeypatch.setattr(unified_stack, "_v1_down", fake_down)

    brought = unified_stack.lease_up(root, lease="story-42", near=near, holder=99999)
    assert brought is not None and brought.ok, brought
    assert brought.data["ready"] == "yes"
    assert brought.data["addresses"]["web"] == "http://web.localhost:18080"

    addr = unified_stack.address(root, "web", copy_name="story-42")
    assert addr.ok and addr.message == "http://web.localhost:18080"

    assert unified_stack.hold(root, "story-42", 77777)

    torn = unified_stack.lease_down(root, lease="story-42", near=near)
    assert torn is not None and torn.ok
    assert torn.data["torn_down"] == "yes"
    assert not runtime.copy_for(root, "story-42").directory.exists()


def test_v1_open_stack_and_reset_preserve_code_repo_and_lease_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    root = _write(tmp_path / "artifacts", {
        ".ostler/config.toml": '[book]\nhome = "artifacts"\nnamespaced = true\n',
        "services/acme/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web app.', entries=(Entry('web', 'http', address='web'),))\n"
        ),
        "services/acme/stack/stack.yml": (
            "services:\n"
            "  web:\n"
            "    about: web server\n"
            "    address: web\n"
        ),
        "services/acme/stack/services/web.yml.j2": (
            "build:\n"
            "  context: {{ repo }}/app\n"
            "image: acme-web:local\n"
        ),
    })
    app_dir = tmp_path / "acme"
    (app_dir / ".git").mkdir(parents=True)
    (app_dir / "app").mkdir(parents=True)
    (app_dir / "app" / "Dockerfile").write_text("FROM alpine:3.20\n", encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))

    env = unified_stack.run_env(root, lease="story-77", near=root / "services" / "acme", holder=4242, code=app_dir)
    assert env is not None
    assert env[runtime.COPY_DIR_ENV].endswith("acme-story-77")

    def fake_up(self: Stack, *, wait_seconds: int = 120, refresh: bool = False) -> None:
        self.copy.mkdir(parents=True, exist_ok=True)
        self.state = {
            "project": self.project_name or f"{self.repository}-fake",
            "secrets": {},
            "ports": {"web": 18080, "gate": 19000},
            "wait_seconds": wait_seconds,
        }
        (self.copy / "state.json").write_text(
            '{"project": "' + str(self.state["project"]) + '", "ports": {"web": 18080}}',
            encoding="utf-8",
        )

    def fake_down(self: Stack) -> None:
        import shutil
        shutil.rmtree(self.copy, ignore_errors=True)

    monkeypatch.setattr(Stack, "up", fake_up)
    monkeypatch.setattr(Stack, "down", fake_down)

    brought = unified_stack.up(
        root, ["acme:web"], copy_name="story-77", holder=4242, code=app_dir, cwd=app_dir
    )
    assert brought.ok, brought.message

    copy = runtime.copy_for(root, "story-77", app_dir)
    manifest = runtime.read_manifest(copy.directory)
    repos = manifest.get("repositories")
    assert isinstance(repos, dict) and repos.get("acme") == str(app_dir)
    expected_holder = manifest["holder"]
    expected_started_by = manifest["started_by"]
    expected_worktree = manifest["worktree"]

    monkeypatch.setenv(addresses.LEASE_ENV, "story-77")
    monkeypatch.setenv(runtime.COPY_DIR_ENV, str(copy.directory))
    reopened = unified_stack.open_v1_stack(root, "acme", copy_name="story-77", code=root)
    assert reopened.repositories.get("acme") == app_dir

    assert unified_stack.reset(root, "story-77", code=root) == 0
    after_reset = runtime.read_manifest(copy.directory)
    reset_repos = after_reset.get("repositories")
    assert isinstance(reset_repos, dict) and reset_repos.get("acme") == str(app_dir)
    assert after_reset.get("holder") == expected_holder
    assert after_reset.get("started_by") == expected_started_by
    assert after_reset.get("worktree") == expected_worktree


def test_env_check_from_artifacts_root_handles_unchecked_out_format0_and_format1_repos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "artifacts", {
        ".ostler/config.toml": '[book]\nhome = "artifacts"\nnamespaced = true\n',
        "services/unchecked0/app/ops/stack.yml": (
            "services:\n"
            "  firebase:\n"
            "    about: emulator\n"
            "    define: services/firebase.yml.j2\n"
            "    address: auth\n"
            "    port: 9099\n"
        ),
        "services/unchecked0/app/ops/services/firebase.yml.j2": (
            "build:\n"
            "  context: {{ repos['unchecked0'] }}/docker/firebase\n"
        ),
        "services/unchecked1/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/unchecked1/stack/stack.yml": (
            "services:\n"
            "  api:\n"
            "    about: api\n"
            "    address: api\n"
        ),
        "services/unchecked1/stack/services/api.yml.j2": (
            "image: alpine:3.20\n"
            "environment:\n"
            '  SELF_REPO: "{{ repos[\'unchecked1\'] }}"\n'
        ),
    })
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))

    outcome = unified_stack.check(root, code=root)
    assert outcome.ok, outcome.message

    import subprocess
    checked_app = tmp_path / "unchecked0"
    checked_app.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(checked_app)], check=True)
    missing_build = unified_stack.check(root, code=checked_app)
    assert not missing_build.ok
    assert "docker/firebase" in missing_build.message


def test_env_run_book_keeps_address_book_when_copy_flag_matches_active_lease(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    import argparse
    from ostler.environments import cli as env_cli

    monkeypatch.setenv(addresses.LEASE_ENV, "qa-123")
    monkeypatch.setenv(addresses.BOOK_ENV, "/tmp/qa-123-addresses.json")

    assert env_cli._run_book(argparse.Namespace(copy=""), "qa-123") == Path("/tmp/qa-123-addresses.json")
    assert env_cli._run_book(argparse.Namespace(copy="qa-123"), "qa-123") == Path("/tmp/qa-123-addresses.json")
    assert env_cli._run_book(argparse.Namespace(copy="other"), "other") is None


def test_a_code_repo_with_a_hyphen_finds_its_stack_and_its_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mixed_artifacts(tmp_path)
    (root / "services/acme").rename(root / "services/acme_shop")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))
    code = tmp_path / "acme-shop"
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    monkeypatch.chdir(code)

    stack = root / "services/acme_shop/stack/stack.yml"
    assert stack_v1.v1_stack_files(root, code) == [stack]
    assert stack_v1.repositories_for(root, code)["acme_shop"] == code
    assert stamping.parse_apps(None, code)["acme_shop"] == str(code)
    assert stamping.parse_apps("acme-shop=/srv/shop", code)["acme_shop"] == "/srv/shop"


def test_a_dockerfile_the_stack_renders_into_its_copy_is_no_missing_build_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _mixed_artifacts(tmp_path)
    checkout = tmp_path / "code"
    checkout.mkdir()
    stack_file = root / "services/acme/stack/stack.yml"
    template = root / "services/acme/stack/services/web.yml.j2"
    build = 'build:\n  context: "{{ repo }}"\n  dockerfile: '
    monkeypatch.setattr(stack_v1, "repositories_for", lambda *_: {stack_v1.v1_repo_name(root, stack_file): checkout})

    template.write_text(build + '"{{ dir }}/web.Dockerfile"\n', encoding="utf-8")
    assert stack_v1.check_file(root, stack_file)[2] == []

    template.write_text(build + "web.Dockerfile\n", encoding="utf-8")
    assert "dockerfile" in stack_v1.check_file(root, stack_file)[2][0]
