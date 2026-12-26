import random
from types import SimpleNamespace
from typing import Any, cast

from ostler import words
from ostler.layered.play.beside import varied
from ostler.layered.play.browser import seen
from ostler.layered.play.drawn import WORDS, Line
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.memory import Memory
from ostler.layered.play.page import Event, Sheet
from ostler.layered.play.pages import OPEN, Pages


class Row(words.Record):
    """One row."""

    id = words.Field(str, unique=True)
    name = words.Field(str)


class ThreadScreen(words.Screen):
    """One thread."""

    address = "/threads/{id}"
    open_to = "everyone"
    takes = {"id": Row.id}
    draft = words.Held(str, starts="", until="page closes")
    layout = words.Column(words.Heading("Thread"))


def test_varied_does_not_reconstruct_record_subclasses_as_tuples():
    item = Row(id="1", name="Ada")
    rng = random.Random(0)
    for _ in range(20):
        out = varied(rng, item, [item])
        assert out == item


def test_sheet_go_same_page_same_params_preserves_held(tmp_path: Any):
    ns = {"Row": Row, "ThreadScreen": ThreadScreen}
    memory = Memory(tmp_path)
    sheet = Sheet(ns, memory)
    sheet.open(ThreadScreen, {"id": "1"})
    sheet.held[sheet.held_key(ThreadScreen.draft, None)] = "hello"

    sheet.go(words.Goes(ThreadScreen, with_={"id": words.Exact("1")}), None)
    assert sheet.held[sheet.held_key(ThreadScreen.draft, None)] == "hello"

    sheet.go(words.Goes(ThreadScreen, with_={"id": words.Exact("2")}), None)
    assert sheet.held == {}


def test_walked_only_restores_memory_for_the_unsaid_step(tmp_path: Any, monkeypatch: Any):
    ns = {"Row": Row, "ThreadScreen": ThreadScreen}
    memory = Memory(tmp_path)
    memory.tables[Row] = [{"id": "1", "name": "Ada"}]
    pages = Pages(ns, cast(Any, SimpleNamespace(memory=memory)), cast(Any, None), cast(Any, None))

    def fake_step(sheet: Any, entry: Any, sends: dict[str, Any], event: Event, done: list[str]) -> list[Any]:
        if event.what == OPEN:
            memory.tables[Row] = [{"id": "1", "name": "Grace"}]
            done.append("open")
            return []
        memory.tables[Row] = [{"id": "1", "name": "UnsaidMutation"}]
        raise Unsaid("button is not on the page any more")

    monkeypatch.setattr(pages, "step", fake_step)
    came = pages.walked(ThreadScreen, {"id": "1"}, [Event(OPEN), Event("press")])

    assert len(came.gone) == 1
    assert memory.tables[Row] == [{"id": "1", "name": "Grace"}]


def test_seen_extracts_text_from_table_cells_and_headers():
    snapshot = """
- table:
  - rowgroup:
    - row:
      - columnheader "Name"
      - columnheader "Actions"
  - rowgroup:
    - row:
      - rowheader "Ada"
      - cell "Active"
      - cell "Edit":
        - button "Edit"
"""
    lines = seen(snapshot)
    assert lines == [
        Line(WORDS, "Name"),
        Line(WORDS, "Actions"),
        Line(WORDS, "Ada"),
        Line(WORDS, "Active"),
        Line("button", "Edit"),
    ]
