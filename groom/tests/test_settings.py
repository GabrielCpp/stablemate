"""``[groom.attend]``: a nested table a dashboard toggle owns, over an env fallback."""

from __future__ import annotations

import tomllib

import pytest

from groom import attend
from groom import settings as groom_settings
from workhorse._vendor.stablemate_core import config as cfgmod
from workhorse.runner.backends.registry import backend_names

_NEIGHBOURS = """\
config_version = 2

[profiles.claude]
cli = "claude"

[profiles.claude.powers.high]
model = "opus"
effort = "high"

[profiles.fast]
cli = "claude"
"""


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    monkeypatch.setenv(cfgmod.CONFIG_PATH_ENV, str(path))
    monkeypatch.delenv(cfgmod.LEGACY_CONFIG_PATH_ENV, raising=False)
    for name in (
        groom_settings.ATTEND_MODE_ENV,
        groom_settings.ATTEND_CLI_ENV,
        groom_settings.ATTEND_PROFILE_ENV,
        groom_settings.ATTEND_DENY_ENV,
    ):
        monkeypatch.delenv(name, raising=False)
    return path


def test_writing_the_section_leaves_its_neighbours_intact(cfg_file):
    cfg_file.write_text(_NEIGHBOURS)

    cfgmod.write_config_section(
        groom_settings.ATTEND_SECTION, {"mode": "headless", "deny": ["push a red pr"]}
    )

    data = tomllib.loads(cfg_file.read_text())
    assert data["profiles"]["claude"]["powers"]["high"] == {"model": "opus", "effort": "high"}
    assert data["profiles"]["fast"] == {"cli": "claude"}
    assert data["groom"]["attend"] == {"mode": "headless", "deny": ["push a red pr"]}
    assert data[cfgmod.CONFIG_VERSION_KEY] == cfgmod.CONFIG_VERSION


def test_writing_the_section_replaces_it_rather_than_merging(cfg_file):
    cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "off", "deny": ["gone"]})
    cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "headless"})

    data = tomllib.loads(cfg_file.read_text())
    assert data["groom"]["attend"] == {"mode": "headless"}


def test_writing_the_section_refuses_a_config_from_the_future(cfg_file):
    cfg_file.write_text(f"{cfgmod.CONFIG_VERSION_KEY} = {cfgmod.CONFIG_VERSION + 1}\n")

    with pytest.raises(cfgmod.ConfigVersionError):
        cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "headless"})


def test_nothing_configured_is_off_by_default(cfg_file):
    settings = groom_settings.resolve_attend_settings()

    assert settings.mode == groom_settings.ATTEND_OFF
    assert settings.cli == groom_settings.BUILTIN_ATTEND_CLI
    assert settings.deny == ()
    assert settings.sources["mode"] == groom_settings.DEFAULT_SOURCE


def test_the_environment_is_read_while_the_key_is_absent(cfg_file, monkeypatch):
    monkeypatch.setenv(groom_settings.ATTEND_MODE_ENV, "session")
    monkeypatch.setenv(groom_settings.ATTEND_DENY_ENV, "Push A Red PR, merge conflict")

    settings = groom_settings.resolve_attend_settings()

    assert settings.mode == "session"
    assert settings.sources["mode"] == groom_settings.ENV_SOURCE
    assert settings.deny == ("push a red pr", "merge conflict")
    assert settings.last_mode == "session"


def test_the_config_wins_over_the_environment(cfg_file, monkeypatch):
    monkeypatch.setenv(groom_settings.ATTEND_MODE_ENV, "session")
    cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "off"})

    settings = groom_settings.resolve_attend_settings()

    assert settings.mode == groom_settings.ATTEND_OFF
    assert settings.sources["mode"] == groom_settings.CONFIG_SOURCE


def test_an_unknown_mode_is_refused_naming_the_key(cfg_file):
    cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "enthusiastic"})

    with pytest.raises(cfgmod.ConfigError, match=r"groom\.attend\.mode"):
        groom_settings.resolve_attend_settings()


def test_the_attendant_treats_an_unreadable_mode_as_off(cfg_file):
    cfgmod.write_config_section(groom_settings.ATTEND_SECTION, {"mode": "enthusiastic"})

    assert attend.settings().mode == groom_settings.ATTEND_OFF


def test_last_mode_round_trips_through_a_save(cfg_file):
    groom_settings.write_attend_settings(
        groom_settings.AttendSettings(mode="session", last_mode="session", cli="claude")
    )
    settings = groom_settings.resolve_attend_settings()
    groom_settings.write_attend_settings(
        groom_settings.AttendSettings(
            mode=groom_settings.ATTEND_OFF, last_mode=settings.last_mode, cli=settings.cli
        )
    )

    off = groom_settings.resolve_attend_settings()
    assert off.mode == groom_settings.ATTEND_OFF
    assert off.last_mode == "session"


def test_profile_resolves_from_config_over_env_over_default(cfg_file, monkeypatch):
    cfg_file.write_text(_NEIGHBOURS + '\n[profiles.codex-fast]\ncli = "codex"\n')

    defaulted = groom_settings.resolve_attend_settings()
    assert defaulted.profile == ""
    assert defaulted.sources["profile"] == groom_settings.DEFAULT_SOURCE
    assert defaulted.profiles["claude"] == ("claude", "fast")
    assert defaulted.profiles["codex"] == ("codex-fast",)
    assert set(defaulted.clis) >= set(backend_names())

    monkeypatch.setenv(groom_settings.ATTEND_PROFILE_ENV, "fast")
    from_env = groom_settings.resolve_attend_settings()
    assert from_env.profile == "fast"
    assert from_env.sources["profile"] == groom_settings.ENV_SOURCE

    groom_settings.write_attend_settings(
        groom_settings.AttendSettings(mode="headless", last_mode="headless", cli="codex", profile="codex-fast")
    )
    from_cfg = groom_settings.resolve_attend_settings()
    assert from_cfg.cli == "codex"
    assert from_cfg.profile == "codex-fast"
    assert from_cfg.sources["cli"] == groom_settings.CONFIG_SOURCE
    assert from_cfg.sources["profile"] == groom_settings.CONFIG_SOURCE


@pytest.mark.parametrize(
    ("cli", "profile", "error_match"),
    [
        ("bogus-cli", "", "Unsupported harness"),
        ("claude", "codex-fast", "belongs to harness 'codex'"),
        ("claude", "no-such-profile", "Unknown profile"),
        ("", "", "Unsupported harness"),
    ],
)
def test_validate_attend_choice_rejects_invalid_harness_or_profile(cfg_file, cli, profile, error_match):
    cfg_file.write_text(_NEIGHBOURS + '\n[profiles.codex-fast]\ncli = "codex"\n')

    with pytest.raises(groom_settings.InvalidAttendSettings, match=error_match):
        groom_settings.validate_attend_choice(cli, profile)


def test_validate_attend_choice_accepts_default_and_matching_profile(cfg_file):
    cfg_file.write_text(_NEIGHBOURS + '\n[profiles.codex-fast]\ncli = "codex"\n')

    assert groom_settings.validate_attend_choice("codex", "") == ("codex", "")
    assert groom_settings.validate_attend_choice("codex", "codex-fast") == ("codex", "codex-fast")
    assert groom_settings.validate_attend_choice("claude", "fast") == ("claude", "fast")
