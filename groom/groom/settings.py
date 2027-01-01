"""The ``[groom.attend]`` and ``[groom.dispatch]`` tables of the home config, resolved with where each value came from."""

from __future__ import annotations

import logging
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from workhorse._vendor.stablemate_core.config import (
    ARTIFACTS_DIR_ENV,
    ConfigError,
    config_path,
    load_home_config,
    resolve_artifacts_dir,
    write_config_section,
    write_config_value,
)
from workhorse._vendor.stablemate_core.schema import HomeConfig
from workhorse.runner.backends.registry import backend_names

logger = logging.getLogger(__name__)

ATTEND_SECTION = "groom.attend"

ATTEND_OFF, ATTEND_SESSION, ATTEND_HEADLESS = "off", "session", "headless"
_ATTEND_MODES = (ATTEND_OFF, ATTEND_SESSION, ATTEND_HEADLESS)

ATTEND_MODE_ENV = "GROOM_ATTEND"
ATTEND_CLI_ENV = "GROOM_ATTEND_CLI"
ATTEND_PROFILE_ENV = "GROOM_ATTEND_PROFILE"
ATTEND_DENY_ENV = "GROOM_ATTEND_DENY"

BUILTIN_ATTEND_CLI = "claude"

CONFIG_SOURCE, ENV_SOURCE, DEFAULT_SOURCE = "config", "environment", "default"


class InvalidAttendSettings(ValueError):
    """An attendant harness or profile choice the config cannot hold."""


def supported_attend_clis() -> tuple[str, ...]:
    """Every supported agent harness in stable order."""
    return tuple(backend_names())


def available_attend_profiles(home: HomeConfig | None = None) -> dict[str, tuple[str, ...]]:
    """Configured profiles grouped by the supported harness each one belongs to."""
    document = home if home is not None else load_home_config()
    grouped: dict[str, list[str]] = {cli: [] for cli in supported_attend_clis()}
    for name, entry in sorted(document.profiles.items()):
        cli = entry.cli_name()
        if cli in grouped:
            grouped[cli].append(name)
    return {cli: tuple(names) for cli, names in grouped.items()}


def validate_attend_choice(
    cli: str,
    profile: str = "",
    home: HomeConfig | None = None,
) -> tuple[str, str]:
    """Validate an attendant harness and optional profile against supported harnesses and config."""
    supported = supported_attend_clis()
    chosen_cli = str(cli).strip().lower()
    if chosen_cli not in supported:
        raise InvalidAttendSettings(
            f"Unsupported harness {chosen_cli!r}. Choose one of: {', '.join(supported)}."
        )
    chosen_profile = str(profile).strip()
    if not chosen_profile:
        return chosen_cli, ""
    document = home if home is not None else load_home_config()
    entry = document.profiles.get(chosen_profile)
    if entry is None:
        raise InvalidAttendSettings(
            f"Unknown profile {chosen_profile!r} for harness {chosen_cli!r}. "
            f"Choose a configured {chosen_cli} profile or leave profile as default."
        )
    owner = entry.cli_name()
    if owner != chosen_cli:
        raise InvalidAttendSettings(
            f"Profile {chosen_profile!r} belongs to harness {owner!r}, not {chosen_cli!r}. "
            f"Choose a {chosen_cli} profile or reset profile to default."
        )
    return chosen_cli, chosen_profile


@dataclass(frozen=True)
class AttendSettings:
    """The effective ``[groom.attend]`` settings, and where each one was read from."""

    mode: str = ATTEND_OFF
    last_mode: str = ATTEND_HEADLESS
    cli: str = BUILTIN_ATTEND_CLI
    profile: str = ""
    deny: tuple[str, ...] = ()
    sources: dict[str, str] = field(default_factory=dict)
    clis: tuple[str, ...] = ()
    profiles: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "last_mode": self.last_mode,
            "cli": self.cli,
            "profile": self.profile,
            "deny": list(self.deny),
            "sources": dict(self.sources),
            "clis": list(self.clis),
            "profiles": {cli: list(names) for cli, names in self.profiles.items()},
        }


def _attend_mode(value: Any, fallback: str) -> str:
    text = str(value).strip().lower() if value is not None else ""
    return text if text in _ATTEND_MODES else fallback


def resolve_attend_settings(home: HomeConfig | None = None) -> AttendSettings:
    """The effective attendant settings: the config wins, the environment is the fallback."""
    document = home if home is not None else load_home_config()
    section = document.groom.attend if document.groom is not None else None
    given = section.model_fields_set if section is not None else set()
    sources: dict[str, str] = {}

    env_mode = os.environ.get(ATTEND_MODE_ENV)
    if section is not None and "mode" in given:
        mode = _attend_mode(section.mode, ATTEND_OFF)
        sources["mode"] = CONFIG_SOURCE
    elif env_mode is not None:
        mode = _attend_mode(env_mode, ATTEND_OFF)
        sources["mode"] = ENV_SOURCE
    else:
        mode = ATTEND_OFF
        sources["mode"] = DEFAULT_SOURCE

    if section is not None and "last_mode" in given:
        last_mode = _attend_mode(section.last_mode, ATTEND_HEADLESS)
        sources["last_mode"] = CONFIG_SOURCE
    elif mode != ATTEND_OFF:
        last_mode = mode
        sources["last_mode"] = sources["mode"]
    else:
        last_mode = ATTEND_HEADLESS
        sources["last_mode"] = DEFAULT_SOURCE
    if last_mode == ATTEND_OFF:
        last_mode = ATTEND_HEADLESS

    env_cli = os.environ.get(ATTEND_CLI_ENV)
    raw_cli = section.cli if section is not None and "cli" in given else ""
    if raw_cli.strip():
        cli = raw_cli.strip().lower()
        sources["cli"] = CONFIG_SOURCE
    elif env_cli is not None and env_cli.strip():
        cli = env_cli.strip().lower()
        sources["cli"] = ENV_SOURCE
    else:
        cli = BUILTIN_ATTEND_CLI
        sources["cli"] = DEFAULT_SOURCE

    env_profile = os.environ.get(ATTEND_PROFILE_ENV)
    if section is not None and "profile" in given:
        profile = section.profile.strip()
        sources["profile"] = CONFIG_SOURCE
    elif env_profile is not None and env_profile.strip():
        profile = env_profile.strip()
        sources["profile"] = ENV_SOURCE
    else:
        profile = ""
        sources["profile"] = DEFAULT_SOURCE

    if section is not None and "deny" in given:
        deny = tuple(item.strip().lower() for item in section.deny if item.strip())
        sources["deny"] = CONFIG_SOURCE
    elif os.environ.get(ATTEND_DENY_ENV):
        raw_env = os.environ.get(ATTEND_DENY_ENV, "")
        deny = tuple(part.strip().lower() for part in raw_env.split(",") if part.strip())
        sources["deny"] = ENV_SOURCE
    else:
        deny = ()
        sources["deny"] = DEFAULT_SOURCE

    return AttendSettings(
        mode=mode,
        last_mode=last_mode,
        cli=cli,
        profile=profile,
        deny=deny,
        sources=sources,
        clis=supported_attend_clis(),
        profiles=available_attend_profiles(document),
    )


def write_attend_mode(mode: str, last_mode: str) -> None:
    """Persist only ``mode`` and ``last_mode`` in ``[groom.attend]``, leaving other keys as stored."""
    write_config_value(f"{ATTEND_SECTION}.mode", mode)
    write_config_value(f"{ATTEND_SECTION}.last_mode", last_mode)


def write_attend_settings(settings: AttendSettings) -> None:
    """Persist the whole ``[groom.attend]`` table from a resolved settings object."""
    write_config_section(
        ATTEND_SECTION,
        {
            "mode": settings.mode,
            "last_mode": settings.last_mode,
            "cli": settings.cli,
            "profile": settings.profile,
            "deny": list(settings.deny),
        },
    )



DISPATCH_SECTION = "groom.dispatch"
WORKFLOWS_KEY = "groom.workflows"

DEFAULT_DISPATCH_CONCURRENCY = 1


def config_mtime() -> float:
    """Last modification time of the home config file, or 0.0 when absent."""
    try:
        return config_path().stat().st_mtime
    except OSError:
        return 0.0


def config_error() -> str | None:
    """Why the home config failed to load, or None when it is readable (or absent)."""
    path = config_path()
    if path.is_file():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
            HomeConfig.model_validate(raw)
        except Exception as exc:  # noqa: BLE001
            return f"{path}: {exc}"
    try:
        load_home_config()
    except ConfigError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


def registered_workflows(home: HomeConfig | None = None) -> list[str]:
    """Manually registered workflow executable paths from ``[groom] workflows``."""
    try:
        document = home if home is not None else load_home_config()
    except Exception:
        logger.warning("dispatch: could not read registered workflows from home config")
        return []
    if document.groom is None:
        return []
    return [entry for entry in document.groom.workflows if str(entry).strip()]


def write_registered_workflows(paths: list[str]) -> None:
    """Persist ``[groom] workflows`` to the home config."""
    write_config_value(WORKFLOWS_KEY, list(paths))


def resolve_dispatch_concurrency(workflow: str, home: HomeConfig | None = None) -> int:
    """How many runs of ``workflow`` may run at once, read from ``[groom.dispatch.<workflow>]`` each time it is asked."""
    try:
        document = home if home is not None else load_home_config()
    except Exception:
        logger.warning("dispatch: could not read the home config, using %d slot", DEFAULT_DISPATCH_CONCURRENCY)
        return DEFAULT_DISPATCH_CONCURRENCY
    section = document.groom.dispatch if document.groom is not None else {}
    queue = section.get(workflow)
    return max(1, queue.concurrency) if queue is not None else DEFAULT_DISPATCH_CONCURRENCY


def configured_workspaces(home: HomeConfig | None = None) -> list[str]:
    """Sorted workspace names declared under ``[workspaces]`` in the stablemate config."""
    try:
        document = home if home is not None else load_home_config()
    except Exception:
        logger.warning("dispatch: could not read workspaces from home config")
        return []
    return sorted(document.workspaces)


def default_launch_dir(home: HomeConfig | None = None) -> str:
    """Default ``Run in`` directory for dispatch forms: the resolved stablemate artifacts dir."""
    env = os.environ.get(ARTIFACTS_DIR_ENV)
    if env:
        return str(Path(env).expanduser().resolve())
    if home is not None:
        if home.artifacts_dir:
            return str(Path(home.artifacts_dir).expanduser().resolve())
    try:
        return str(resolve_artifacts_dir())
    except Exception:
        logger.warning("dispatch: could not resolve artifacts_dir from home config")
        return ""
