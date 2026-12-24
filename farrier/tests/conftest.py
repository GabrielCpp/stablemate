"""Suite-wide guarantees: no shipped base, no real cache, no reading the developer's real config."""

from __future__ import annotations

from pathlib import Path

import pytest

from farrier import check_commands, cli, commit_lint, layers
from farrier import sync as sync_module
from farrier._vendor.stablemate_core import base_cache, config
from farrier._vendor.stablemate_core.schema import HomeConfig
from home_install import agent_library, isolated_home

pytest_plugins = ["private_tmp"]


@pytest.fixture(autouse=True)
def _no_shipped_base(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(
        layers,
        "SHIPPED_BASE",
        tmp_path_factory.mktemp("no-shipped-base") / "base_library",
    )
    monkeypatch.setenv(
        base_cache.CACHE_DIR_ENV, str(tmp_path_factory.mktemp("stablemate-cache"))
    )


@pytest.fixture(autouse=True)
def _no_real_config(tmp_path_factory, monkeypatch):
    monkeypatch.setenv(
        config.CONFIG_PATH_ENV,
        str(tmp_path_factory.mktemp("stablemate-config") / "config.toml"),
    )
    monkeypatch.setattr(config, "legacy_config_paths", list)


@pytest.fixture
def library(tmp_path: Path) -> Path:
    return agent_library(tmp_path)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return isolated_home(tmp_path, monkeypatch)


@pytest.fixture
def wired_library(monkeypatch: pytest.MonkeyPatch, library: Path, tmp_path: Path) -> Path:
    monkeypatch.setattr(cli, "resolve_library_dir", lambda _cli: library)
    monkeypatch.setattr(check_commands, "resolve_library_dir", lambda _cli: library)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(cli, "load_home_config", lambda: HomeConfig())
    monkeypatch.setattr(check_commands, "load_home_config", lambda: HomeConfig())
    monkeypatch.setattr(sync_module, "farrier_executable", lambda: "/bin/farrier")
    monkeypatch.setattr(commit_lint, "farrier_executable", lambda: "/bin/farrier")
    return library
