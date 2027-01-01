from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from litestar.testing import TestClient

from groom import app as groom_app
from groom import state, store

MISCONFIGURED_TOML = """\
config_version = 2

[profiles.claude-deep]
cli = "claude"

[groom.attend]
mode = "headless"
last_mode = "headless"
cli = "codex"
profile = "claude-deep"
deny = []
"""


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg = tmp_path / "config.toml"
    cfg.write_text(MISCONFIGURED_TOML, encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("WORKHORSE_CONFIG", raising=False)
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    for name in ("GROOM_ATTEND", "GROOM_ATTEND_CLI", "GROOM_ATTEND_PROFILE", "GROOM_ATTEND_DENY"):
        monkeypatch.delenv(name, raising=False)
    store.reset()
    return cfg


def test_disabling_attendant_succeeds_when_existing_profile_mismatches_harness(env: Path) -> None:
    try:
        with TestClient(app=groom_app.create_app()) as client:
            resp = client.post("/api/settings/attend", json={"enabled": False})
        assert resp.status_code == 201
        assert resp.json()["mode"] == "off"
        saved = tomllib.loads(env.read_text(encoding="utf-8")).get("groom", {}).get("attend", {})
        assert saved.get("mode") == "off"
        assert saved.get("last_mode") == "headless"
    finally:
        state.WORKFLOWS.clear()
        store.reset()
