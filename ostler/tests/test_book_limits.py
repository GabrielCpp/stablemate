"""Each journey has its own time limit, taken from its past passes or its author's estimate, and a play that outlives it is stopped."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from book_todo import edited, run_book
from conftest import git, write
from ostler.book import Journey, Sandbox, Seed, limits
from ostler.book.journey import JourneyResult
from ostler.book.limits import Allowed, Limits


class Quick(Journey):
    """A journey with an estimate."""

    estimate_s = 40


class Unstated(Journey):
    """A journey with no estimate."""


def passed(journey: type[Journey], took: float) -> JourneyResult:
    return JourneyResult(journey, "http", took_s=took)


def late(journey: type[Journey]) -> JourneyResult:
    return JourneyResult(journey, "http", took_s=100.0, timed_out=True)


@pytest.fixture(autouse=True)
def no_past_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every play here starts with no pass on record, whatever the worker played before."""
    monkeypatch.setenv(limits.HOME_ENV, str(tmp_path / "past"))


@pytest.fixture
def kept(tmp_path: Path) -> Limits:
    return Limits(tmp_path / "plays" / "services.api.json")


def test_a_journey_that_never_passed_gets_three_times_its_estimate(kept: Limits):
    assert kept.of(Quick).seconds == 120


def test_a_journey_with_no_estimate_and_no_pass_gets_ten_minutes(kept: Limits):
    assert kept.of(Unstated).seconds == 600


def test_a_pass_replaces_the_estimate_and_the_slowest_of_the_last_five_counts(kept: Limits):
    kept.keep(passed(Quick, 500))
    assert kept.of(Quick).seconds == 1500
    for took in (30, 31, 90, 32, 33):
        kept.keep(passed(Quick, took))
    assert kept.of(Quick).seconds == 270


def test_a_fast_journey_still_gets_a_minute(kept: Limits):
    kept.keep(passed(Quick, 0.4))
    assert kept.of(Quick).seconds == 60


def test_a_journey_that_did_not_pass_leaves_no_time(kept: Limits):
    kept.keep(late(Quick))
    assert kept.of(Quick).seconds == 120


def test_the_minutes_given_to_a_run_replace_every_limit(kept: Limits):
    kept.keep(passed(Quick, 30))
    given = Limits(kept.path, 25)
    assert given.of(Quick).seconds == given.of(Unstated).seconds == 1500


def test_a_damaged_record_is_read_as_no_pass(kept: Limits):
    write(kept.path, "{not json")
    assert kept.of(Quick).seconds == 120


def test_two_timeouts_in_a_row_stop_the_play_and_a_pass_between_them_does_not(kept: Limits):
    kept.keep(late(Quick))
    kept.keep(passed(Unstated, 1))
    kept.keep(late(Quick))
    assert not kept.stopped
    kept.keep(late(Unstated))
    assert kept.stopped


def test_one_step_waits_no_longer_than_its_journey_has_left(monkeypatch: pytest.MonkeyPatch):
    now = [1000.0]
    monkeypatch.setattr(limits, "CLOCK", lambda: now[0])
    assert Allowed.left_ms(600_000) == 600_000
    Allowed.begin(60)
    now[0] += 45
    assert Allowed.left_ms(600_000) == 15_000
    assert Allowed.left_ms(2_000) == 2_000
    now[0] += 45
    assert Allowed.left_ms(600_000) == 1
    Allowed.finish(passed(Quick, 0))
    assert Allowed.left_ms(600_000) == 600_000


def test_a_command_that_never_ends_is_cut_when_its_journey_has_no_time_left():
    sandbox = Sandbox(Seed(), {}, ("PATH",))
    Allowed.begin(0.5)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            sandbox.run([sys.executable, "-c", "import time; time.sleep(60)"], None)
    finally:
        Allowed.finish(passed(Quick, 0))
        sandbox.discard()


JOURNEYS = "services/api/journeys"
HANGS = """        from ostler.book import limits
        limits.CLOCK = lambda was=limits.CLOCK: was() + 100_000
"""


def test_a_journey_that_outlives_its_limit_is_a_timeout_and_the_play_carries_on(root: Path, todo_app: Any, tmp_path: Path):
    edited(root, f"{JOURNEYS}/clear_the_list.py", "        yield AddTodo(dust)\n", HANGS + "        yield AddTodo(dust)\n")
    done = run_book(["run", "services.api", "--no-stack", "--out", str(tmp_path / "out")], todo_app.port, cwd=root)
    lines = done.stdout.splitlines()
    assert done.returncode == 1, done.stdout + done.stderr
    at = next(n for n, line in enumerate(lines) if line.startswith("TIMEOUT  ClearTheList"))
    assert lines[at + 1] == "      stopped at its limit of 60 s: 3 times the book's estimate, 20 s"
    assert "Vacuum" in lines[at + 2]
    assert lines[at + 3] == "      to play it alone with more time: --journey ClearTheList --partial --journey-minutes 2"
    assert any(line.startswith("PASS  WrongTurns") for line in lines)
    assert any(line.startswith("cells: ") and not line.startswith("cells: 0 ") for line in lines)
    close = lines[lines.index("verdict"):]
    assert "1 timed out" in close[1]
    assert close[2:] == ["red: timeouts", "TIMEOUT  ClearTheList"]
    assert "## TIMEOUT ClearTheList" in (tmp_path / "out" / "api.md").read_text()
    times = json.loads(next(limits.home().glob("book_todo/services.api.json")).read_text())
    assert "WrongTurns" in times and "ClearTheList" not in times


def test_two_timeouts_in_a_row_stop_the_play(root: Path, todo_app: Any, tmp_path: Path):
    done = run_book(["run", "services.api", "--no-stack", "--journey-minutes", "0", "--out", str(tmp_path / "out")], todo_app.port, cwd=root)
    lines = done.stdout.splitlines()
    assert done.returncode == 1, done.stdout + done.stderr
    assert sum(1 for line in lines[:lines.index("verdict")] if line.startswith("TIMEOUT  ")) == 2
    assert "stopped after 2 timeouts in a row: 3 journeys, the cells, the input classes and the platform not played" in lines
    assert any(line.startswith("cells: 0 played") for line in lines)
    assert "red: timeouts" in lines


def committed(root: Path) -> None:
    git("init", "-q", "-b", "main", str(root))
    save(root)


def save(root: Path) -> None:
    git("-C", str(root), "add", "-A")
    git("-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "book")


def estimates_asked(root: Path, name: str = "services.api") -> list[str]:
    done = run_book(["check", name], 1, cwd=root)
    return [line for line in done.stdout.splitlines() if "estimate_s" in line]


def add_journey(root: Path, estimate: str = "") -> None:
    write(root / JOURNEYS / "one_chore.py", f'''from ostler.book import Journey

from ..endpoints import AddTodo
from ..fixtures import todo


class OneChore(Journey):
    """Ana writes down one chore."""
{estimate}
    def steps(self, today):
        yield AddTodo(todo("Sweep"))
''')
    edited(root, f"{JOURNEYS}/__init__.py", "ALL = (", "from .one_chore import OneChore\n\nALL = (OneChore, ")


def test_the_check_asks_a_new_journey_for_its_estimate_and_leaves_the_others_alone(root: Path):
    committed(root)
    assert estimates_asked(root) == []
    git("-C", str(root), "switch", "-q", "-c", "story")
    add_journey(root)
    asked = estimates_asked(root)
    assert len(asked) == 1 and "journey OneChore" in asked[0]
    save(root)
    assert estimates_asked(root) == asked


def test_a_new_journey_with_an_estimate_is_not_asked_for_one(root: Path):
    committed(root)
    git("-C", str(root), "switch", "-q", "-c", "story")
    add_journey(root, "\n    estimate_s = 5\n")
    assert estimates_asked(root) == []


def test_a_book_that_moved_has_no_new_journey(root: Path):
    committed(root)
    git("-C", str(root), "switch", "-q", "-c", "move")
    (root / "services" / "api").rename(root / "services" / "chores")
    assert estimates_asked(root, "services.chores") == []


def test_a_book_outside_git_has_no_new_journey(root: Path):
    assert estimates_asked(root) == []
