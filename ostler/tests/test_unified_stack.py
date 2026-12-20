"""Tests for the unified `ostler.stack` owner across Format 0 and Format 1 stacks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ostler import stack as unified_stack
from ostler.environments import runtime
from ostler.qa import addresses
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

    def fake_up(self: Stack) -> None:
        self.copy.mkdir(parents=True, exist_ok=True)
        self.state = {
            "project": self.project_name or f"{self.repository}-fake",
            "secrets": {"db-pass": "generated"},
            "ports": {"db": 15432, "web": 18080, "cli": 18081, "gate": 19000},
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
