from __future__ import annotations

import json
import time
import tomllib
from pathlib import Path

import pytest
from litestar.testing import TestClient
from workhorse.runner import backends as agent_cli
from workhorse.runner import transcript as wh_transcript

from groom import app as groom_app
from groom import attend, attend_ledger, attend_runner, attend_transcript, state, store

PROFILES_TOML = """\
config_version = 2

[profiles.claude-deep]
cli = "claude"

[profiles.claude-deep.powers.high]
model = "claude-opus-4-6"
effort = "high"

[profiles.codex-fast]
cli = "codex"

[profiles.codex-fast.powers.high]
model = "gpt-5.4"
effort = "medium"

[profiles.opencode-pro]
cli = "opencode"
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text(PROFILES_TOML)
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("WORKHORSE_CONFIG", raising=False)
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    for name in ("GROOM_ATTEND", "GROOM_ATTEND_CLI", "GROOM_ATTEND_PROFILE", "GROOM_ATTEND_DENY"):
        monkeypatch.delenv(name, raising=False)
    store.reset()
    yield tmp_path, cfg
    state.WORKFLOWS.clear()
    store.reset()


def test_http_settings_round_trip_filters_resets_and_rejects_invalid(env):
    _tmp_path, cfg = env
    with TestClient(app=groom_app.create_app()) as client:
        initial = client.get("/api/settings/attend")
        assert initial.status_code == 200
        body = initial.json()
        assert body["cli"] == "claude"
        assert body["profile"] == ""
        assert body["sources"]["cli"] == "default"
        assert body["sources"]["profile"] == "default"
        assert body["profiles"]["claude"] == ["claude-deep"]
        assert body["profiles"]["codex"] == ["codex-fast"]
        assert body["profiles"]["opencode"] == ["opencode-pro"]
        assert set(body["clis"]) >= {"antigravity", "claude", "codex", "copilot", "opencode", "pi"}

        saved_claude = client.post(
            "/api/settings/attend",
            json={"enabled": True, "cli": "claude", "profile": "claude-deep"},
        )
        assert saved_claude.status_code == 201
        assert saved_claude.json()["cli"] == "claude"
        assert saved_claude.json()["profile"] == "claude-deep"
        assert saved_claude.json()["sources"]["cli"] == "config"
        assert saved_claude.json()["sources"]["profile"] == "config"

        switched = client.post("/api/settings/attend", json={"cli": "codex"})
        assert switched.status_code == 201
        assert switched.json()["cli"] == "codex"
        assert switched.json()["profile"] == ""

        saved_codex = client.post(
            "/api/settings/attend",
            json={"cli": "codex", "profile": "codex-fast"},
        )
        assert saved_codex.status_code == 201
        reopened = client.get("/api/settings/attend").json()
        assert reopened["cli"] == "codex"
        assert reopened["profile"] == "codex-fast"
        assert reopened["sources"]["cli"] == "config"
        assert reopened["sources"]["profile"] == "config"

        bad_cli = client.post("/api/settings/attend", json={"cli": "unknown-harness", "profile": ""})
        assert bad_cli.status_code == 422
        assert "Unsupported harness" in bad_cli.json()["error"]

        wrong_owner = client.post("/api/settings/attend", json={"cli": "codex", "profile": "claude-deep"})
        assert wrong_owner.status_code == 422
        assert "belongs to harness 'claude'" in wrong_owner.json()["error"]

        missing_profile = client.post("/api/settings/attend", json={"cli": "codex", "profile": "ghost"})
        assert missing_profile.status_code == 422
        assert "Unknown profile" in missing_profile.json()["error"]

        bad_type = client.post("/api/settings/attend", json={"cli": 123})
        assert bad_type.status_code == 422

        persisted = tomllib.loads(cfg.read_text())["groom"]["attend"]
        assert persisted["cli"] == "codex"
        assert persisted["profile"] == "codex-fast"


@pytest.mark.parametrize(
    ("cli", "expected"),
    [
        ("claude", "cd /repo && claude --resume sess-1"),
        ("codex", "cd /repo && codex resume sess-1"),
        ("antigravity", "cd /repo && agy --conversation sess-1"),
        ("copilot", "cd /repo && copilot --session-id sess-1"),
        ("opencode", "cd /repo && opencode --session sess-1"),
        ("pi", "cd /repo && pi --session-id sess-1"),
    ],
)
def test_resume_command_matches_each_supported_harness(cli, expected):
    assert attend_transcript.resume_command(cli, "sess-1", "/repo") == expected
    assert attend_transcript.resume_command(cli, "", "/repo") == ""


def test_headless_launch_uses_workhorse_backend_captures_transcript_and_shows_resume(env, monkeypatch):
    tmp_path, _cfg = env
    monkeypatch.setenv("GROOM_ATTEND", "headless")
    monkeypatch.setenv("GROOM_ATTEND_CLI", "codex")
    monkeypatch.setenv("GROOM_ATTEND_PROFILE", "codex-fast")

    captured_calls: list[dict[str, object]] = []
    exported_payload = json.dumps({"session": "codex-sess-42", "messages": [{"role": "assistant", "text": "done"}]})

    class FakeBackend(agent_cli.AgentBackend):
        name = "codex"

        def execute(self, turn: agent_cli.TurnRequest) -> str:
            captured_calls.append({"prompt": turn.prompt, "model": turn.model, "effort": turn.effort})
            if turn.session_id_path is not None:
                turn.session_id_path.write_text("codex-sess-42", encoding="utf-8")
            return "Handled the gate."

    monkeypatch.setattr(attend_runner, "get_backend", lambda name: FakeBackend())
    monkeypatch.setattr(wh_transcript, "store_files", lambda backend, sid: [])
    monkeypatch.setattr(wh_transcript, "export_session", lambda backend, sid: exported_payload.encode("utf-8"))

    run_dir = tmp_path / "run-1"
    run_dir.mkdir()
    workspace = tmp_path / "repo"
    workspace.mkdir()
    state.RUNS["run-1"] = {
        "run_id": "run-1",
        "workflow": "okf-builder",
        "run_dir": str(run_dir),
        "workspace": str(workspace),
        "status": "running",
        "state": "blocked",
        "blocked": {"reason": "test gate", "gate_path": "docs/gate.md"},
    }

    job = attend.attend_gate(
        run_id="run-1",
        workflow="okf-builder",
        run_dir=str(run_dir),
        workspace=str(workspace),
        gate_path="docs/gate.md",
        question="test gate",
    )
    assert job is not None

    deadline = time.monotonic() + 5.0
    row = attend_ledger.attend_get(job.job_id)
    while time.monotonic() < deadline and (row is None or row["status"] == attend_ledger.ATTEND_RUNNING):
        time.sleep(0.02)
        row = attend_ledger.attend_get(job.job_id)

    assert len(captured_calls) == 1
    assert captured_calls[0]["model"] == "gpt-5.4"
    assert captured_calls[0]["effort"] == "medium"

    row = attend_ledger.attend_by_session("codex-sess-42")
    assert row is not None
    assert row["cli"] == "codex"
    assert row["profile"] == "codex-fast"
    assert row["exit_code"] == 0

    assert attend_transcript.has_body("codex-sess-42")
    with TestClient(app=groom_app.create_app()) as client:
        detail = client.get("/api/attend/sessions/codex-sess-42")
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["record"]["cli"] == "codex"
        assert payload["record"]["profile"] == "codex-fast"
        assert payload["resume"] == f"cd {workspace} && codex resume codex-sess-42"


def test_copy_session_supports_store_files_and_missing_transcript(env, monkeypatch):
    tmp_path, _cfg = env
    src_file = tmp_path / "codex-log.jsonl"
    src_file.write_text(
        json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "Checked gate"}}) + "\n"
    )
    monkeypatch.setattr(wh_transcript, "store_files", lambda backend, sid: [src_file])
    monkeypatch.setattr(wh_transcript, "export_session", lambda backend, sid: None)

    assert attend_transcript.copy_session("sess-store-1", cli="codex") > 0
    assert attend_transcript.has_body("sess-store-1")

    monkeypatch.setattr(wh_transcript, "store_files", lambda backend, sid: [])
    assert attend_transcript.copy_session("sess-missing", cli="codex") == 0
    assert attend_transcript.has_body("sess-missing") is False


def test_resolve_attend_settings_lowercases_env_cli(env, monkeypatch):
    from groom import settings as groom_settings

    monkeypatch.setenv("GROOM_ATTEND_CLI", " CODEX ")
    resolved = groom_settings.resolve_attend_settings()
    assert resolved.cli == "codex"
    assert resolved.sources["cli"] == "environment"
    assert resolved.profiles.get(resolved.cli) == ("codex-fast",)
