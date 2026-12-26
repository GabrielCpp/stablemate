import random
from types import SimpleNamespace
from typing import Any, cast

from ostler import words
from ostler.layered.play.asking import Asked
from ostler.layered.play.beside import varied
from ostler.layered.play.browser import seen
from ostler.layered.play.calling import Came, send
from ostler.layered.play.drawn import WORDS, Line
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.memory import Memory
from ostler.layered.play.page import Event, Sheet
from ostler.layered.play.pages import OPEN, Pages
from ostler.layered.play.session import Session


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


class RefusedCommand(words.Result):
    """Unknown command refused."""


class UnknownCommand(words.Core):
    """Refuse an unknown command."""

    results = (RefusedCommand,)

    def run(self):
        outcome = RefusedCommand()
        return outcome


class AnythingElseCommand(words.Entry):
    """Any other command."""

    on = words.command
    address = "anything else"
    runs = UnknownCommand
    answers = {RefusedCommand: words.Shows(words.command, exit=2)}


class SampleService(words.Service):
    """Sample service."""

    entries = (AnythingElseCommand,)


class ListCommand(words.Entry):
    """Command taking list arguments."""

    on = words.command
    address = "tool WORDS"
    takes = {
        "words": words.From("argument", name="WORDS", of=words.Field(list[str])),
        "mods": words.From("argument", name="--mods", of=words.Field(list[str])),
        "ban": words.From("argument", name="--ban", of=words.Field(list[str])),
    }


def test_session_looks_excludes_anything_else(tmp_path: Any):
    ns = {
        "UnknownCommand": UnknownCommand,
        "AnythingElseCommand": AnythingElseCommand,
        "SampleService": SampleService,
    }
    session = Session(ns, tmp_path, cast(Any, None))
    assert session.looks == []


def test_send_command_expands_list_and_tuple_arguments():
    seen_lines: list[list[str]] = []

    class FakeApp:
        def command(self, line: list[str], text: str = "", settings: Any = None) -> Came:
            seen_lines.append(line)
            return Came(0)

    asked = Asked(ListCommand, {"words": ["a", "b"], "mods": ("m1", "m2"), "ban": []}, "")
    send(asked, cast(Any, FakeApp()), ListCommand.takes)
    assert seen_lines == [["tool", "a", "b", "--mods", "m1", "m2"]]
