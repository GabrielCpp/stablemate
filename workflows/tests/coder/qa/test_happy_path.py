"""QA proves a story by one journey: which one it picks, and what happens when none can be played."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import (
    FOOTER,
    JOURNEY,
    _add_web_book,
    _Agent,
    _Book,
    _flow,
    _module_of,
    _plan_md,
    _Stack,
    affected_report,
    book,
    index_text,
    lane,
    played_journeys,
    stack,
)
from coder.qa.test_surface_plan import _seed_proof
from workhorse_workflows.coder.qa.happy_path import written_journeys

__all__ = ["book", "lane", "stack"]

JOURNEYS = "services/api/journeys/lists.py"
BEFORE = """
class KeptOne(Journey):
    def steps(self):
        yield Open.by(reader)


class ChangedOne(Journey):
    def steps(self):
        yield Open.by(reader)


class DroppedOne(Journey):
    def steps(self):
        yield Open.by(reader)
"""
EDITED = """
class KeptOne(Journey):
    def steps(self):
        yield Open.by(reader)


class ChangedOne(Journey):
    def steps(self):
        yield Export.by(reader)
"""
ADDED = """

class AddedOne(book.Journey):
    def steps(self):
        yield Import.by(reader)


class Helper(Shared):
    words = "import"
"""


@pytest.fixture
def proven(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., tuple[Any, list[tuple[str, list[str]]]]]:
    """Commit BEFORE, let the builder commit `after`, run QA and return its outcome with each play's module and journeys."""

    def run(after: str = "", listed: tuple[str, ...] = ("KeptOne", "ChangedOne", "AddedOne", JOURNEY), **kwargs: Any) -> tuple[Any, list[tuple[str, list[str]]]]:
        _Agent(lane, built="").build(JOURNEYS, BEFORE)
        scripted = book(**kwargs)
        monkeypatch.setattr("coder.qa.test_flow.index_text", lambda module: index_text(module, listed))
        agent = _Agent(lane, built="")
        agent.build("services/api/records.py", "# changed\n", footer=FOOTER)
        if after:
            agent.build(JOURNEYS, after, footer=FOOTER)
        result = drive_flow(_flow(), env(), agent)
        return result, [(_module_of(argv), played_journeys(argv)) for argv in scripted.argv["run"]]

    return run


def test_the_journey_the_story_added_is_the_only_one_played(proven: Callable[..., Any]) -> None:
    result, plays = proven(EDITED + ADDED, on_run=_seed_proof)

    assert result.status == "passed", result
    assert plays == [("services.api", ["AddedOne", "ChangedOne", JOURNEY])]
    assert "- happy path: `AddedOne` of `api`" in _plan_md() and "- play exit: 0" in _plan_md()


def test_with_none_added_the_edited_journey_is_played(proven: Callable[..., Any]) -> None:
    result, plays = proven(EDITED, on_run=_seed_proof)
    assert result.status == "passed", result
    assert plays == [("services.api", ["ChangedOne", JOURNEY])]


def test_with_none_written_no_unrelated_journey_is_played(proven: Callable[..., Any]) -> None:
    report = affected_report(only=["ListX", "BuildX"], by_journey=["KeptOne", "ChangedOne"])

    result, plays = proven(plans={"services.api": report}, on_run=_seed_proof)

    assert result.status == "passed" and plays == [("services.api", ["KeptOne", "ChangedOne"])], (result, plays)


def test_direct_journeys_alone_do_not_substitute_for_a_written_journey(proven: Callable[..., Any]) -> None:
    report = affected_report(by_journey=["KeptOne"], direct_only=["ListX"], direct_journeys=["ChangedOne"])

    result, plays = proven(plans={"services.api": report}, on_run=_seed_proof)

    assert result.status == "passed" and plays == [("services.api", ["KeptOne", "ChangedOne"])], (result, plays)


def test_a_change_no_journey_reaches_goes_back_to_the_builder_with_nothing_played(proven: Callable[..., Any]) -> None:
    diff = {"app_files": 2, "book_files": 0, "not_computed": {"count": 1, "paths": ["docs/a.md"]}}

    result, plays = proven(plans={"services.api": affected_report(only=["ListX"], by_journey=[], diff=diff)})

    assert result.status == "refix" and plays == [], (result, plays)
    [problem] = result.problems
    assert "the story's happy path" in problem and "3 " in problem, problem


def test_a_written_journey_the_book_does_not_list_is_red_and_named(proven: Callable[..., Any]) -> None:
    """The book tool plays nothing for a name it does not know and exits 0, so the story would pass with no proof."""
    result, plays = proven(EDITED + ADDED, listed=("KeptOne", "ChangedOne"))

    assert result.status == "refix" and plays == [], (result, plays)
    assert "does not list AddedOne" in result.problems[0], result.problems


def test_a_red_happy_path_goes_back_to_the_builder(proven: Callable[..., Any]) -> None:
    result, plays = proven(EDITED + ADDED, run=(1,))

    assert result.status == "refix" and len(plays) == 1, (result, plays)
    assert "run said exit 1" in result.problems[0] and "- play exit: 1" in _plan_md()


def test_a_story_that_changes_a_service_and_the_screen_over_it_is_walked_through_the_screen(
    lane: Path, git: Callable[..., Any], write: Callable[[Path, str], Path], book: Callable[..., _Book], stack: _Stack,
    env: Callable[..., RunEnv], drive_flow: Callable[..., Any],
) -> None:
    """The route on the screen goes through the service too, and a play of the service alone leaves the screen unproven."""
    _add_web_book(lane, git, write)
    over = {"book": "services.web", "book_kind": "product", "only": ["ShowHome"], "elements": ["Home"], "paths": []}
    scripted = book(
        changed={"services.web": "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"},
        plans={"services.api": affected_report(direct_only=["ListX"], direct_journeys=[JOURNEY], dependent_books=[over])},
        on_run=_seed_proof,
    )
    agent = _Agent(lane)
    journey = f"class {JOURNEY}(Journey):\n    def steps(self):\n        yield Open.by(reader)\n"
    agent.build(JOURNEYS, journey, footer=FOOTER)
    agent.build("services/web/journeys/home.py", journey, footer=FOOTER)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert [_module_of(argv) for argv in scripted.argv["run"]] == ["services.api", "services.web"]


def test_a_three_layer_book_plays_the_entry_the_change_names(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    """Its routes are entries, and it refuses a journey, so a story on it would else be sent back for one forever."""
    _Agent(lane, built="").build("services/api/service.py", "from ostler.words import about\n")
    report = affected_report(only=["AddTodo", "ReadTodo"], by_journey=[], direct_only=["AddTodo", "ReadTodo"], direct_journeys=[])
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert argv[argv.index("--only") + 1] == "AddTodo,ReadTodo" and played_journeys(argv) == [], argv


@pytest.mark.parametrize("before, played", [({}, "ShareTodo"), ({"share": "address = 'POST /old'"}, "ShareTodo"), ({"share": ""}, "AddTodo")])
def test_a_three_layer_book_plays_an_entry_the_story_wrote_before_one_it_reaches(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any],
    before: dict[str, str], played: str,
) -> None:
    """The entry the story wrote is the one a person asked for. An older entry that shares its core proves nothing of it."""
    entry = "class ShareTodo(Entry):\n    on = call\n    {}\n"
    now = "address = 'POST /share'"
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "from ostler.words import about\n")
    for text in before.values():
        held.build("services/api/entries/share_todo.py", entry.format(text or now))
    scripted = book(plans={"services.api": affected_report(only=["AddTodo", "ShareTodo"], by_journey=[], direct_only=["AddTodo", "ShareTodo"], direct_journeys=[])}, on_run=_seed_proof)
    agent = _Agent(lane, built="")
    agent.build("services/api/records.py", "# changed\n", footer=FOOTER)
    if before.get("share", "new"):
        agent.build("services/api/entries/share_todo.py", entry.format(now), footer=FOOTER)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    played_entries = argv[argv.index("--only") + 1].split(",")
    assert played_entries[0] == played and set(played_entries) == {"AddTodo", "ShareTodo"}, argv


def test_what_is_played_is_logged_as_activity_before_the_play(proven: Callable[..., Any], caplog: pytest.LogCaptureFixture) -> None:
    seen: list[str] = []

    def before() -> None:
        seen.extend(r.getMessage() for r in caplog.records if getattr(r, "activity", False) and "AddedOne" in r.getMessage())

    with caplog.at_level(logging.INFO):
        proven(EDITED + ADDED, on_run=before)

    assert seen, "nothing told the operator what was about to be played"


def test_only_classes_that_are_journeys_and_changed_count_as_written(lane: Path, git: Callable[..., Any]) -> None:
    agent = _Agent(lane, built="")
    agent.build(JOURNEYS, BEFORE)
    base = git(lane, "rev-parse", "HEAD").stdout.strip()
    agent.build(JOURNEYS, EDITED + ADDED)

    assert written_journeys(lane, [JOURNEYS, "services/api/gone.py"], base) == (["AddedOne"], ["ChangedOne"])

