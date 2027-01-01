from __future__ import annotations

from pathlib import Path

import pytest

from groom import attend_transcript
from groom import settings as groom_settings
from workhorse.config_run import AgentResilience
from workhorse.runner.backends import TurnRequest
from workhorse.runner.backends import antigravity as antigravity_backend

CONFIG_WITH_UPPERCASE_CLI = """\
config_version = 2

[profiles.codex-fast]
cli = "codex"

[groom.attend]
mode = "headless"
last_mode = "headless"
cli = "CODEX"
profile = "codex-fast"
deny = []
"""


def test_antigravity_resume_command_uses_the_backend_binary() -> None:
    turn = TurnRequest(
        prompt="check gate",
        node_id="attend:job-1",
        session_id_path=None,
        model=None,
        prompt_path=None,
        timeout=60.0,
        resilience=AgentResilience(),
        cwd=None,
        add_dirs=None,
        effort=None,
        agent=None,
        delegates=(),
        models=(),
    )
    binary = antigravity_backend.command(turn, "check gate", "sess-1")[0]
    assert (
        attend_transcript.resume_command("antigravity", "sess-1", "/repo")
        == f"cd /repo && {binary} --conversation sess-1"
    )


def test_resolve_attend_settings_lowercases_cli_for_profile_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "config.toml"
    cfg.write_text(CONFIG_WITH_UPPERCASE_CLI, encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("WORKHORSE_CONFIG", raising=False)
    for name in ("GROOM_ATTEND", "GROOM_ATTEND_CLI", "GROOM_ATTEND_PROFILE", "GROOM_ATTEND_DENY"):
        monkeypatch.delenv(name, raising=False)

    resolved = groom_settings.resolve_attend_settings()

    assert resolved.cli == "codex"
    assert resolved.profiles.get(resolved.cli) == ("codex-fast",)
