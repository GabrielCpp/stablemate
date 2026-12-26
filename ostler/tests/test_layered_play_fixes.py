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


class SubcommandOptions(words.Entry):
    """Command with global and parent options before subcommands."""

    on = words.command
    address = "tool inspect SOURCE VALUE tile AT"
    takes = {
        "output_dir": words.From("argument", name="--output-dir", of=words.Field(str), before=1),
        "source": words.From("argument", name="SOURCE", of=words.Field(str)),
        "value": words.From("argument", name="VALUE", of=words.Field(str)),
        "size": words.From("argument", name="--size", of=words.Field(str), before="tile"),
        "no_water": words.From("argument", name="--no-water", of=words.Field(bool), before="tile"),
        "at": words.From("argument", name="AT", of=words.Field(str)),
        "level": words.From("argument", name="--level", of=words.Field(str)),
    }


def test_send_command_places_before_options_ahead_of_subcommand():
    seen_lines: list[list[str]] = []

    class FakeApp:
        def command(self, line: list[str], text: str = "", settings: Any = None) -> Came:
            seen_lines.append(line)
            return Came(0)

    asked = Asked(
        SubcommandOptions,
        {
            "output_dir": "/tmp/out",
            "source": "--seed",
            "value": "1",
            "size": "M",
            "no_water": True,
            "at": "0,0",
            "level": "0",
        },
        "",
    )
    send(asked, cast(Any, FakeApp()), SubcommandOptions.takes)
    assert seen_lines == [
        ["tool", "--output-dir", "/tmp/out", "inspect", "--seed", "1", "--size", "M", "--no-water", "tile", "0,0", "--level", "0"]
    ]


class GateDenied(words.Result):
    """Caller not let in."""


class GateOk(words.Result):
    """Caller let in."""


class CheckGate(words.Core):
    """Always refuse the caller."""

    results = (GateOk, GateDenied)

    def run(self):
        outcome = GateDenied()
        return outcome


class BadBody(words.Result):
    """Body could not be read."""


class AcceptedItems(words.Result):
    """Items accepted."""


class KeepItems(words.Core):
    """Keep items."""

    takes = {"items": words.Field([dict])}
    results = (AcceptedItems,)

    def run(self, items):
        outcome = AcceptedItems()
        return outcome


class GatedBodyEntry(words.Entry):
    """Entry whose body is parsed before auth and accepts a JSON list."""

    on = words.call
    address = "POST /items"
    open_to = GateOk
    body = words.Body(
        missing=BadBody,
        unreadable=BadBody,
        after=BadBody,
        capitals="other",
        longest=1024,
        too_large=BadBody,
        before_gate=True,
    )
    takes = {"items": words.From("body", name="*", of=words.Field([dict]), missing=BadBody)}
    runs = KeepItems
    answers = {
        AcceptedItems: words.Shows(words.call, status=204),
        BadBody: words.Shows(words.call, status=400),
        GateDenied: words.Shows(words.call, status=401),
    }


def test_body_before_gate_short_circuits_before_open_to(tmp_path: Any):
    from ostler.layered.play.cases import Picker
    from ostler.layered.play.expecting import expected
    from ostler.layered.play.odd import Oddly

    ns = {
        "GateDenied": GateDenied,
        "GateOk": GateOk,
        "CheckGate": CheckGate,
        "BadBody": BadBody,
        "AcceptedItems": AcceptedItems,
        "KeepItems": KeepItems,
        "GatedBodyEntry": GatedBodyEntry,
    }
    memory = Memory(tmp_path)
    picker = Picker(ns, memory)
    odd = Oddly(ns, [GatedBodyEntry], picker.base, picker)
    asked = next(odd.bodies(GatedBodyEntry))
    assert asked.before_gate is True
    says = expected(ns, asked, memory)
    assert says.end is BadBody
    assert says.fact("status") == 400


def test_picker_fresh_list_of_dicts_sends_json_array_whole_body(tmp_path: Any):
    from ostler.layered.play.cases import Picker

    memory = Memory(tmp_path)
    picker = Picker({}, memory)
    items = picker.fresh(words.Field([dict]))
    assert items == [{}]

    seen_calls: list[tuple[str, str, dict[str, str], bytes | None]] = []

    class FakeApp:
        def call(self, method: str, path: str, headers: dict[str, str], body: bytes | None) -> Came:
            seen_calls.append((method, path, dict(headers), body))
            return Came(204)

    asked = Asked(GatedBodyEntry, {"items": items}, "")
    send(asked, cast(Any, FakeApp()), GatedBodyEntry.takes)
    assert seen_calls == [("POST", "/items", {"Content-Type": "application/json"}, b"[{}]")]


class Tag(words.Record):
    """Extra record on a result."""

    label = words.Field(str)


class MixedListDone(words.Result):
    """Holds rows of Row plus a Tag."""

    rows = [Row]
    tag = Tag


class EmitAndReturn(words.Core):
    """Yields Emit and returns MixedListDone."""

    results = (MixedListDone,)

    def run(self):
        yield words.Emit(words.call, stream=("ping", {"type": words.Exact("ping")}))
        outcome = MixedListDone(rows=[Row(id="1", name="Ada")], tag=Tag(label="v1"))
        return outcome


class MixedListEntry(words.Entry):
    """Entry whose answer mixes Row and Tag fields in one list."""

    on = words.call
    address = "GET /mixed"
    runs = EmitAndReturn
    answers = {
        MixedListDone: words.Shows(
            words.call,
            status=200,
            body=[{"id": Row.id, "tag": Tag.label}],
        )
    }


class LoggedAround(words.Around):
    """Adds an access log line with a free client placeholder."""

    entries = "all"
    on = words.call
    free = {"client": "connection address differs each call"}
    adds = words.Shows(words.command, out=words.Exact('{client} "{method} {path}" {status} {reason}'))


def test_around_free_emit_and_mixed_record_list(tmp_path: Any):
    from ostler.layered.play.draws import Draws
    from ostler.layered.play.expecting import expected
    from ostler.layered.play.logs import Logs
    from ostler.layered.play.showing import told_as

    ns = {
        "Row": Row,
        "Tag": Tag,
        "MixedListDone": MixedListDone,
        "EmitAndReturn": EmitAndReturn,
        "MixedListEntry": MixedListEntry,
        "LoggedAround": LoggedAround,
    }
    memory = Memory(tmp_path)

    class FakeApp:
        def call(self, method: str, path: str, headers: dict[str, str], body: bytes | None) -> Came:
            return Came(200, '[{"id": "1", "tag": "v1"}]')

    asked = Asked(MixedListEntry, {}, "")
    sent = send(asked, cast(Any, FakeApp()), {})
    assert sent.wire["reason"] == "OK"

    says = expected(ns, asked, memory)
    assert says.end is MixedListDone
    assert "client" in says.told.free
    assert told_as(says.fact("body"), says.told) == [{"id": "1", "tag": "v1"}]

    logs = Logs(ns)
    logs.note("MixedListEntry", sent, says, Draws())
    assert list(logs.held('127.0.0.1:54321 "GET /mixed" 200 OK\n', "")) == []
