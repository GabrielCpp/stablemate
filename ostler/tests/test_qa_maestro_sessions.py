"""A Maestro session record whose CLI died is retired, and one that still beats is kept."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from ostler.qa import maestro_sessions
from ostler.qa.drivers import LocalLauncher, PythonDriver
from ostler.qa.maestro_sessions import retire_dead_sessions
from ostler.qa.session import QaSession

from conftest import write


def _put(store: Path, text: str) -> None:
    scratch = store.with_name("sessions.beat")
    scratch.write_text(text, encoding="utf-8")
    os.replace(scratch, store)


class Beating:
    """The clock the wait reads: each sleep passes its time and lets the live CLI rewrite its own record once."""

    def __init__(self, store: Path) -> None:
        self.store = store
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        lines = self.store.read_text(encoding="utf-8").split("\n")
        _put(self.store, "\n".join(f"ANDROID_live={1000 + self.now}" if line.startswith("ANDROID_live=") else line for line in lines))


@pytest.fixture
def beating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Beating:
    clock = Beating(tmp_path / "sessions")
    monkeypatch.setattr(maestro_sessions, "time", clock)
    return clock


def test_a_missing_store_retires_nothing_and_stays_missing(tmp_path: Path) -> None:
    store = tmp_path / "sessions"
    assert retire_dead_sessions(store, wait=0.5) == []
    assert not store.exists()


def test_a_record_that_stops_beating_is_dropped_and_the_live_one_kept(beating: Beating) -> None:
    beating.store.write_text("ANDROID_dead=1792414344023\n\nbroken line\nANDROID_live=1000", encoding="utf-8")
    assert retire_dead_sessions(beating.store, wait=1.0) == ["ANDROID_dead"]
    assert beating.store.read_text(encoding="utf-8") == f"ANDROID_live={1000 + beating.now}"


def test_a_record_that_keeps_beating_is_left_alone_before_the_wait_ends(beating: Beating) -> None:
    beating.store.write_text("ANDROID_live=1000", encoding="utf-8")
    assert retire_dead_sessions(beating.store, wait=10.0) == []
    assert beating.now < 1.0
    assert beating.store.read_text(encoding="utf-8").startswith("ANDROID_live=")


PLAN = '''\
from ostler_qa import Qa, plan, scenario, target
import os, time

plan(run_id="qa-sessions", story="sessions")

api = target("api")


@scenario(target=api, mechanism="live", covers=["ac:1"])
def leaves_a_session_record(qa: Qa) -> None:
    """Writes a Maestro-style session record, then outlives its timeout without touching it again."""
    with open(os.environ["SESSION_STORE"], "w") as handle:
        handle.write("ANDROID_orphan=1792414344023")
    time.sleep(60)
'''


def test_the_launcher_retires_the_record_a_killed_scenario_left(repo: Path) -> None:
    module = repo / "qa_plan.py"
    write(module, PLAN)
    spec = repo / "docs/specs/story-1"
    spec.mkdir(parents=True, exist_ok=True)
    store = repo / "sessions"
    session = QaSession.create(spec, "qa-sessions-1", "story-1", {})
    launcher = LocalLauncher(kill_grace=1.0, session_store=store)
    driver = PythonDriver(session, "api", {"driver": "python", "module": str(module)}, root=repo, variables={}, launcher=launcher)
    context = {"root": str(repo), "spec_dir": str(spec), "qa_dir": str(session.qa_dir)}
    os.environ["SESSION_STORE"] = str(store)
    try:
        _records, _output, _code, timed_out = launcher.execute(driver, "leaves-a-session-record", 1.0, context)
    finally:
        del os.environ["SESSION_STORE"]
    assert timed_out
    assert store.read_text(encoding="utf-8") == ""
