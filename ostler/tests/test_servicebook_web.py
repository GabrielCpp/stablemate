"""A play of web screens in a real browser: what an action leads to is judged, and so is the record it was to change."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import BrowserType, Error as PlaywrightError

from servicebook_desk import DeskStack, LAYERED, LOOPBACK, MODULE, Notes, alone, desk_stack, lay

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part

PAGE = """<!doctype html><title>Notes</title><main></main><script>
const main = document.querySelector("main")
const send = {send}
const refused = {refused}
const prefix = "{prefix}"
async function board() {{
  history.pushState(null, "", "{lands}")
  const told = await (await fetch(prefix + "/notes")).json()
  main.innerHTML = "<h1>Notes</h1><ul></ul>"
  for (const each of told.notes) {{
    const line = document.createElement("li")
    line.textContent = each.text
    main.querySelector("ul").append(line)
  }}
}}
async function keep() {{
  const text = document.querySelector("input").value
  const button = document.querySelector("button")
  if (send) {{
    button.textContent = "{waits}"
    const said = await fetch(prefix + "/notes", {{method: "POST", body: JSON.stringify({{text}})}})
    button.textContent = "Keep"
    if (!said.ok || refused) {{
      const alert = document.createElement("p")
      alert.setAttribute("role", "alert")
      alert.textContent = "Not kept"
      main.append(alert)
      return
    }}
  }}
  await board()
}}
main.innerHTML = '<h1>New note</h1><label>Text <input></label><button>Keep</button>'
document.querySelector("button").onclick = keep
</script>"""
WEB = {
    **LAYERED,
    "service.py": """
        from ostler.book import Entry, Service

        service = Service("notes", about="Keeps short notes.", app="app",
                          entries=(Entry("api", "http", address="notes"), Entry("ui", "page", address="{front}")))
        """,
    "surface/web/notes.py": """
        from ostler.servicebook import From, GoesTo, Interaction, Part, Screen, Shows
        from ...model import writer
        from ..api.notes import AddNote, ListNotes

        class Compose(Screen):
            \"\"\"Asks for the words of a note.\"\"\"
            path = "/"
            by = writer
            title = Part("heading", "New note")
            text = Part("textbox", "Text")
            keep = Part("button", "Keep")
            refused = Part("alert")
            source = "app/notes.py::add"
            def result(self):
                return Shows(Compose.title, Compose.text, Compose.keep)

        class Board(Screen):
            \"\"\"Shows every note.\"\"\"
            path = "/board"
            by = writer
            title = Part("heading", "Notes")
            listed = From(ListNotes)
            source = "app/notes.py::listed"
            def result(listed):
                return Shows(Board.title)

        class KeepIt(Interaction):
            \"\"\"Types a note and keeps it.\"\"\"
            on = Compose
            touches = (Compose.text, Compose.keep)
            kept = From(AddNote)
            source = "app/notes.py::add"
            def result(kept):
                if kept.code == 201:
                    return GoesTo(Board)
                return Shows(Compose.title, Compose.text, Compose.keep, Compose.refused)

        class KeepItWhileTheApiIsSlow(Interaction):
            \"\"\"Keeps a note, and the button says so until the API answers.\"\"\"
            on = Compose
            touches = (Compose.text, Compose.keep)
            reads = (AddNote,)
            source = "app/notes.py::add"
            def result(self):
                return Shows(Compose.title, Compose.text, Part("button", "Keeping"))
        """,
    "proving/journeys.py": """
        from ostler.book import Journey
        from ..model import writer
        from ..surface.web.notes import Compose, KeepIt

        class KeepOne(Journey):
            \"\"\"A writer keeps a note and sees the board.\"\"\"
            def steps(self):
                yield Compose.by(writer)
                yield KeepIt.by(writer, text="{text}")
        """,
}

SLOWLY = {
    "proving/slowly.py": """
        from ostler.book import Journey
        from ostler.servicebook import hold, release, until
        from ..model import writer
        from ..surface.api.notes import AddNote
        from ..surface.web.notes import Board, Compose, KeepItWhileTheApiIsSlow

        class KeepOneSlowly(Journey):
            \"\"\"A writer sees that a note is being kept, then the board that holds it.\"\"\"
            def steps(self):
                yield Compose.by(writer)
                yield hold(AddNote)
                yield KeepItWhileTheApiIsSlow.by(writer, text="{text}")
                kept = yield release(AddNote)
                yield until(Board.by(writer), lambda page: kept.text and page.seen, within="5 seconds")

        class LeaveWhileItIsKept(Journey):
            \"\"\"A writer sees that a note is being kept, and leaves before it is.\"\"\"
            def steps(self):
                yield Compose.by(writer)
                yield hold(AddNote)
                yield KeepItWhileTheApiIsSlow.by(writer, text="{text}")
        """,
}


class Fronted(DeskStack):
    """The desk behind a gateway: the browser reaches the notes at the gateway's address alone."""

    def addresses(self) -> dict[str, str]:
        return {**super().addresses(), "notes": "http://notes.invalid", "front": self.address}


@contextmanager
def site(notes: Notes, page: str, prefix: str) -> Iterator[str]:
    class Site(BaseHTTPRequestHandler):
        def answer(self, code: int, kind: str, body: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body.encode())))
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self) -> None:
            if self.path == f"{prefix}/notes":
                self.answer(200, "application/json", json.dumps({"notes": notes.kept}))
            else:
                self.answer(200, "text/html", page)

        def do_POST(self) -> None:
            code, body = notes.add(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.answer(code, "application/json", body if isinstance(body, str) else json.dumps(body))

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield LOOPBACK.format(server.server_port)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def play(root: Path, monkeypatch: pytest.MonkeyPatch, notes: Notes, *, text: str = "buy milk", journeys: tuple[str, ...] = ("KeepOne",), **page: str) -> Report:
    monkeypatch.setattr("ostler.servicebook.pages.SHOWS_SECONDS", 5)
    told = {"send": "true", "refused": "false", "prefix": "", "lands": "/board", "waits": "Keeping", **page}
    way = "front" if told["prefix"] else "notes"
    lay(root, {name: each.replace("{text}", text).replace("{front}", way) for name, each in {**WEB, **(SLOWLY if {"KeepOneSlowly", "LeaveWhileItIsKept"} & {*journeys} else {})}.items()})
    with alone(), site(notes, PAGE.format(**told), told["prefix"]) as address:
        library = Library(root)
        stack = desk_stack(root, address)
        if told["prefix"]:
            front = Part("front", "The way in.", "", address="front", needs=("notes",), forwards={"/api": "notes"})
            stack = Fronted(stack.file, {}, stack.home, parts={**stack.parts, "front": front})
            stack.address = address
        return play_on(stack, library, library.book(MODULE), journeys)


def told(report: Report) -> list[tuple[str, str]]:
    return [(each.element, f"{each.book} / {each.service}") for each in report.findings]


def test_a_call_still_held_when_the_journey_ends_is_dropped_without_a_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    notes = Notes()
    report = play(tmp_path, monkeypatch, notes, journeys=("LeaveWhileItIsKept",))

    assert told(report) == [], report.text()
    assert notes.kept == []
    assert "CancelledError" not in caplog.text


@pytest.mark.parametrize("prefix", ["", "/api"])
@pytest.mark.parametrize("text", ["buy milk", "buy milk and bread"])
def test_an_action_is_held_to_the_screen_its_answer_leads_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str, prefix: str
) -> None:
    report = play(tmp_path, monkeypatch, Notes(), text=text, prefix=prefix)

    assert told(report) == [], report.text()
    assert report.counts["journeys"] == [1, 1]


@pytest.mark.parametrize(("page", "expected"), [
    ({}, []),
    ({"waits": "Keep"}, ["KeepItWhileTheApiIsSlow"]),
    ({"send": "false"}, ["KeepItWhileTheApiIsSlow", "AddNote"]),
], ids=["waits", "says nothing", "never asks"])
def test_a_page_is_seen_waiting_while_its_call_is_held_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page: dict[str, str], expected: list[str]
) -> None:
    notes = Notes()

    report = play(tmp_path, monkeypatch, notes, journeys=("KeepOneSlowly",), **page)

    assert [each.element for each in report.findings] == expected, report.text()
    assert len(notes.kept) == (0 if "send" in page else 1)


@pytest.mark.parametrize("named", ["KeepIt", "Compose", "Board"])
def test_naming_a_screen_or_an_act_plays_the_journeys_that_go_through_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: str
) -> None:
    report = play(tmp_path, monkeypatch, Notes(loses=True), journeys=(named,))

    assert report.counts["journeys"] == [0, 1], report.text()


def test_a_named_screen_no_journey_goes_through_is_told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    screens = WEB["surface/web/notes.py"]
    board = screens[screens.index("        class Board"):screens.index("        class KeepIt")]
    monkeypatch.setitem(WEB, "surface/web/notes.py", screens.rstrip() + "\n\n" + board.replace("Board", "Attic").replace("/board", "/attic"))
    report = play(tmp_path, monkeypatch, Notes(), journeys=("Attic",))

    assert "journeys" not in report.counts
    assert "not played: no journey goes through Attic" in report.notes


@pytest.mark.parametrize(("notes", "page", "part"), [
    (Notes(loses=True), {}, "listed 0 without it"),
    (Notes(), {"send": "false"}, "asks AddNote / never asked it"),
    (Notes(), {"refused": "true"}, "opens /board"),
    (Notes(loses=True), {"prefix": "/api"}, "listed 0 without it"),
    (Notes(), {"lands": "/elsewhere"}, "opens /board"),
], ids=["loses the note", "never sends it", "says it failed", "loses it behind a gateway", "lands elsewhere"])
def test_an_app_that_does_not_do_what_the_action_says_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, notes: Notes, page: dict[str, str], part: str
) -> None:
    found = told(play(tmp_path, monkeypatch, notes, **cast(Any, page)))

    assert any(part in said for _, said in found), found


@pytest.mark.parametrize(("call", "expected"), [("AddNote", []), ("ListNotes", [("Compose", "asks ListNotes / never asked it")])])
def test_opening_a_form_is_held_to_what_it_reads_and_not_to_what_it_saves_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: str, expected: list[tuple[str, str]]
) -> None:
    form = WEB["surface/web/notes.py"].replace(
        'refused = Part("alert")', f'refused = Part("alert")\n            made = From({call})', 1).replace("def result(self)", "def result(made)", 1)
    monkeypatch.setitem(WEB, "surface/web/notes.py", form)

    assert told(play(tmp_path, monkeypatch, Notes())) == expected


ASKED = """refused = Part("alert")
            counted = OneOf({counts}, alone="the page counts them")
            listed = From(ListNotes, Unreachable, collapse={{"listed": (200,), "lost": (Unreachable,)}})"""
ANSWERED = """def result(self):
                if self.counted == "some" and self.listed == "lost":
                    return Shows(Compose.title, Compose.text, Compose.keep, Compose.refused)
                return"""


@pytest.mark.parametrize(("counts", "expected"), [
    ('"some", "none"', []),
    ('"some"', [("Compose", "asks ListNotes / never asked it")]),
], ids=["a case shows without the call", "every case needs the call"])
def test_a_call_only_some_cases_need_is_due_when_no_case_goes_without_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, counts: str, expected: list[tuple[str, str]]
) -> None:
    form = WEB["surface/web/notes.py"].replace("import From,", "import OneOf, Unreachable, From,").replace(
        'refused = Part("alert")', ASKED.format(counts=counts), 1).replace("def result(self):\n                return", ANSWERED, 1)
    monkeypatch.setitem(WEB, "surface/web/notes.py", form)

    assert told(play(tmp_path, monkeypatch, Notes())) == expected


LOOKS = """class Kept(Gives):
            pass

        class LookUp(Action):
            \"\"\"Finds the notes, asking for them when none are held here.\"\"\"
            held = OneOf({held}, alone="the browser keeps them")
            listed = From(ListNotes, Unreachable, collapse={{"listed": (200,), "lost": (Unreachable,)}})
            source = "app/notes.py::listed"
            def result(self):
                if self.held == "asked" and self.listed == "lost":
                    return Nowhere()
                return Kept()

        class Nowhere(Gives):
            pass

        class Compose(Screen):"""


@pytest.mark.parametrize("stated", ["looked = From(LookUp)", "reads = (LookUp,)"], ids=["taken", "read"])
@pytest.mark.parametrize(("held", "expected"), [
    ('"asked", "kept"', []),
    ('"asked"', [("Compose", "asks ListNotes / never asked it")]),
], ids=["the action may go without the call", "the action needs the call"])
def test_a_call_the_screen_shows_nothing_of_is_due_when_the_action_that_makes_it_needs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stated: str, held: str, expected: list[tuple[str, str]]
) -> None:
    form = WEB["surface/web/notes.py"].replace("import From,", "import Action, Gives, OneOf, Unreachable, From,").replace(
        "class Compose(Screen):", LOOKS.format(held=held), 1).replace('refused = Part("alert")', f'refused = Part("alert")\n            {stated}', 1)
    monkeypatch.setitem(WEB, "surface/web/notes.py", form)

    assert told(play(tmp_path, monkeypatch, Notes())) == expected


def test_each_journey_opens_a_browser_nobody_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    title = "'<h1>' + (localStorage.getItem(\"used\") ? \"Welcome back\" : \"New note\") + '</h1>"
    page = PAGE.replace("'<h1>New note</h1>", title).replace("</script>", 'localStorage.setItem("used", "yes")\n</script>')
    monkeypatch.setitem(play.__globals__, "PAGE", page)
    first = WEB["proving/journeys.py"]
    monkeypatch.setitem(WEB, "proving/journeys.py", first.rstrip() + "\n\n" + first[first.index("        class KeepOne"):].replace("KeepOne", "KeepAnother"))

    report = play(tmp_path, monkeypatch, Notes(), journeys=("KeepOne", "KeepAnother"))

    assert told(report) == [], report.text()
    assert report.counts["journeys"] == [2, 2]


def test_a_browser_that_does_not_start_is_the_finding_and_the_next_play_starts_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise PlaywrightError("no browser is installed")

    with monkeypatch.context() as absent:
        absent.setattr(BrowserType, "launch", refuse)
        found = told(play(tmp_path / "absent", absent, Notes()))

    assert any("no browser is installed" in said for _, said in found), found
    assert told(play(tmp_path / "present", monkeypatch, Notes())) == []
