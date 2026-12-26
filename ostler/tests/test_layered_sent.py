"""What an app does when it starts, and what is sent to it as it stands: a whole body, or a file on standard input."""

import dataclasses
import json

import pytest

from layered_breaks import BOOKS
from layered_crud_app import CrudApp
from ostler import words
from ostler.layered import checking
from ostler.layered.play.calling import Came
from ostler.layered.play.session import Session

CRUD = BOOKS / "crud"


def played(app, book, *added):
    service = book["CrudService"]
    service.entries = (*service.entries, *added)
    return Session({**book, **{each.__name__: each for each in added}}, CRUD, app).play()


def boot(book, told):
    class Boot(words.Entry):
        """The app starts with one note."""

        on = words.machine
        address = "starts"
        takes = {"title": "Welcome"}
        runs = book["CreateNote"]
        answers = {book["Created"]: told}

    return Boot


@pytest.mark.parametrize("does", [True, False])
def test_what_the_app_writes_when_it_starts_is_there_on_the_first_read(does):
    book, app = checking.opened(CRUD), CrudApp()
    if does:
        app.add("Welcome")

    came = played(app, book, boot(book, words.Shows(words.machine, listens=8080)))

    assert came.unsaid == {}
    assert bool(came.findings) is not does


class WordApp(CrudApp):
    """The notes, with an answer of its own for any other address of one part, and two uses that tell a size."""

    def __init__(self):
        super().__init__()
        self.lines = []
        self.typed = []

    def call(self, method, path, headers, body):
        if (method, path) in (("PUT", "/size"), ("PUT", "/named")):
            named = json.loads(body).get("title", "") if path == "/named" and body[-1:] == b"}" else ""
            return Came(200, json.dumps({"size": len(body), "title": named}), headers={"Content-Type": "application/json"})
        came = super().call(method, path, headers, body)
        lost = method == "GET" and path.count("/") == 1 and path != "/notes"
        return dataclasses.replace(came, code=410) if lost else came

    def command(self, words, text="", settings=None):
        self.lines.append(words)
        self.typed.append(text)
        return Came(0, f"{len(text)}\n") if words == ["notes", "size"] else super().command(words, text)


def test_an_address_that_another_entry_takes_is_no_use_of_anything_else():
    book = checking.opened(CRUD)

    class Lost(words.Entry):
        """Any other page."""

        on = words.call
        address = "GET /{word}"
        open_to = "everyone"
        takes = {"word": words.From("path", of=words.Field(str))}
        gives = words.Shows(words.call, status=410, body={"error": words.Exact("no such address")})

    came = played(WordApp(), book, Lost)

    assert came.findings == []


class Sized(words.Result):
    size = words.Field(int)
    title = words.Field(str)


class Size(words.Core):
    results = (Sized,)

    def run(self, raw: bytes, title: str):
        return Sized(size=len(raw), title=title)


@pytest.mark.parametrize("kind", [str, bytes])
@pytest.mark.parametrize("path", ["/size", "/named"])
def test_a_body_is_sent_as_it_stands(kind, path):
    title = words.Field(str, least=1, longest=9)

    class PutSize(words.Entry):
        """Tells how long a body is."""

        on = words.call
        address = f"PUT {path}"
        open_to = "everyone"
        takes = {"raw": words.From("body", name="*", of=words.Field(kind), starts=kind()),
                 "title": words.From("body", of=title, starts="") if path == "/named" else ""}
        body = words.Body(missing="empty", unreadable="empty", after="ignored", capitals="other", longest="no limit")
        runs = Size
        answers = {Sized: words.Shows(words.call, status=200, body={"size": Sized.size, "title": Sized.title})}

    came = played(WordApp(), {**checking.opened(CRUD), "Size": Size, "Sized": Sized}, PutSize)

    assert not [each for each in came.findings if each.entry == "PutSize" and "body)" not in each.step]
    assert ("PutSize", "Sized") in came.reached


def sizes(kind):
    class SizeByCommand(words.Entry):
        """Tells how long a file is."""

        on = words.command
        address = "notes size"
        takes = {"raw": words.From("input", of=words.Field(kind), starts=b""), "title": ""}
        runs = Size
        answers = {Sized: words.Shows(words.command, out=words.Exact("{size}"), exit=0)}

    return SizeByCommand


def test_a_file_reaches_a_command_on_its_standard_input():
    app = WordApp()

    came = played(app, {**checking.opened(CRUD), "Size": Size, "Sized": Sized}, sizes(bytes))

    assert not [each for each in came.findings if each.entry == "SizeByCommand"]
    assert ("SizeByCommand", "Sized") in came.reached
    assert any(app.typed)


def test_a_command_with_an_input_no_value_fits_is_told_and_never_run():
    app = WordApp()

    came = played(app, {**checking.opened(CRUD), "Size": Size, "Sized": Sized}, sizes(set))

    assert [each for each in came.unsaid if each.startswith("SizeByCommand: an input of type set")]
    assert ["notes", "size"] not in app.lines
