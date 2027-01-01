"""Suite-wide isolation that no single test file can give itself."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import logging
from collections.abc import Iterator

import pytest

pytest_plugins = ["private_tmp", "quiet_network", "_dispatch_queue_support", "_machine_support"]

for _name in [name for name in os.environ if name.startswith("GROOM_")]:
    del os.environ[_name]


@pytest.fixture(autouse=True)
def _logging_handlers_do_not_outlive_the_test() -> Iterator[None]:
    """Put every logger's handlers back the way the test found them."""
    loggers = [logging.getLogger(), *(
        logger for logger in logging.Logger.manager.loggerDict.values()
        if isinstance(logger, logging.Logger)
    )]
    saved = {logger: list(logger.handlers) for logger in loggers}
    yield
    for logger in [logging.getLogger(), *logging.Logger.manager.loggerDict.values()]:
        if isinstance(logger, logging.Logger):
            logger.handlers[:] = saved.get(logger, [])


@pytest.fixture(autouse=True)
def _notifications_outlive_the_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a raised notification on screen past any test's run, so a loaded machine cannot expire it before the test reads it."""
    monkeypatch.setattr("groom.tui.app.GroomTui.NOTIFICATION_TIMEOUT", 3600.0)


@pytest.fixture(autouse=True, scope="session")
def _playwright_assertions_wait_as_a_safety_net() -> None:
    """Size Playwright's assertion deadline for a hung page, not a quiet machine."""
    try:
        from playwright.sync_api import expect
    except ImportError:
        return
    expect.set_options(timeout=30_000)


TOOL_CACHE = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", TOOL_CACHE)
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path_factory.mktemp("stablemate-cache")))
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


class _RefusingSupervisor:
    def spawn(self, *args, **kwargs):
        raise RuntimeError("groom tests never spawn a real process")


@pytest.fixture(autouse=True, scope="session")
def _no_real_spawn() -> Iterator[None]:
    from groom import attend_runner, dispatch_launch
    from workhorse.runner import process as workhorse_process

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(dispatch_launch, "ProcessSupervisor", _RefusingSupervisor)
        patch.setattr(attend_runner._AttendSupervisor, "spawn", _RefusingSupervisor.spawn)
        patch.setattr(workhorse_process.ProcessSupervisor, "spawn", _RefusingSupervisor.spawn)
        yield


def _live_is_running() -> bool:
    import sys

    module = sys.modules.get("test_a11y_dynamic")
    return module is not None and getattr(module, "_LIVE", None) is not None


def _reset_module_state() -> None:
    from groom import app, live, norms, state

    state.RUNS.clear()
    state.EVENTS.clear()
    state.HISTORIES.clear()
    state._gate_locks.clear()
    norms.reset()
    app._TAILS.clear()
    app._TAIL_RUNS.clear()
    app._FIGURES_RUNNING.clear()
    app._FIGURES_DIRTY.clear()
    if _live_is_running():
        kept_loop = live._loop
        live.reset()
        live._loop = kept_loop
    else:
        state.HISTORY_LOCK = asyncio.Lock()
        live.reset()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    items.sort(
        key=lambda item: (
            item.path.name.endswith("_dynamic.py"),
            item.get_closest_marker("xdist_group") is None,
        )
    )


@pytest.fixture(autouse=True)
def _close_playwright_before_non_dynamic(request: pytest.FixtureRequest) -> None:
    if not request.path.name.endswith("_dynamic.py"):
        import sys

        module = sys.modules.get("test_a11y_dynamic")
        if module is not None and hasattr(module, "close_live"):
            module.close_live()


@pytest.fixture(autouse=True, scope="module")
def _module_state_does_not_outlive_the_module() -> Iterator[None]:
    _reset_module_state()
    yield
    _reset_module_state()


@pytest.fixture(autouse=True, scope="session")
def _live_dashboard_closes_with_session() -> Iterator[None]:
    import sys

    yield
    module = sys.modules.get("test_a11y_dynamic")
    if module is not None and hasattr(module, "close_live"):
        module.close_live()
