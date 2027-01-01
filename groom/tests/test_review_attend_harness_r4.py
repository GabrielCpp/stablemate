from __future__ import annotations

import tomllib
from pathlib import Path

import _attend_harness_support as harness
import pytest
from litestar.testing import TestClient

from groom import app as groom_app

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
    return harness.isolate_config(tmp_path, monkeypatch, MISCONFIGURED_TOML)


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
        harness.reset_env()
