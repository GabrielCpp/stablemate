"""A value made new for each run is a text its author can compare, nest and send."""

from __future__ import annotations

import json
from pathlib import Path

from servicebook_desk import Notes
from test_servicebook_scenarios import SCENARIO, play, root

from ostler.servicebook.supplied import unique

__all__ = ["root"]
KEPT = SCENARIO.replace("import Journey, step", "import Journey, step, unique").replace(
    'note = yield AddNote.by(writer, text="buy milk")', 'text = unique("m-{}")\n            note = yield AddNote.by(writer, text=text)',
).replace('assert note.text == "buy milk"', "assert note.text == text")
FIXED = SCENARIO.replace("import Journey, step", "import Journey, fixture, step, unique").replace("import writer", "import Note, writer").replace("    class NotesU1", """    @fixture(Note)
    def noted(text=unique("m-{}")):
        return (yield AddNote.by(writer, text=text))

    class NotesU1""").replace('note = yield AddNote.by(writer, text="buy milk")', "note = yield noted()\n            other = yield noted()").replace(
    'assert note.text == "buy milk"', "assert note.text != other.text")


def test_a_scenario_compares_the_value_it_sent_with_what_the_app_answered(root: Path) -> None:
    assert play(root, Notes(), KEPT).findings == []


def test_each_call_of_a_fixture_takes_a_new_value(root: Path) -> None:
    assert play(root, Notes(), FIXED).findings == []


def test_a_new_value_goes_inside_a_payload() -> None:
    order = unique("order-{}")

    assert json.loads(json.dumps({"orderId": order})) == {"orderId": order}
    assert order != unique("order-{}")
