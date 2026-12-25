import pytest

from layered_breaks import folder, joined, replaced
from layered_crud_app import CrudApp
from ostler.layered import checking
from ostler.layered.play.calling import Came
from ostler.layered.play.session import Session

HEADERS = 'adds = Shows(call, header={"Content-Type": Exact("application/json")})'
LINES = 'Shows(command, out=Exact("{method} {path} {status}"), err=Exact("at {pattern}"))'
START = """
port = Setting(int, sources=("PORT",), starts=8080)

class Starts(Entry):
    on = machine; address = "starts"
    gives = (Shows(machine, listens=port), Shows(command, err=Exact("notes: ready")))

class Stops(Entry):
    on = machine; address = "stops"
    gives = Shows(command, err=Exact("notes: closed"))
"""


@pytest.fixture
def book(tmp_path):
    """The notes, with a line for each call, one for each failing store, and one at the start and the stop."""
    text = replaced(joined("crud"), HEADERS, HEADERS.replace("adds = ", "adds = (") + f",\n            {LINES})")
    text = replaced(text, "class CrudService(Service):", f"{START}\nclass CrudService(Service):")
    text = replaced(text, "entries = (", "entries = (Starts, Stops, ")
    at = text.index("    without = {")
    text = text[:at] + text[text.index("}", at) + 1 :]
    folder(text, tmp_path / "book")
    return tmp_path / "book"


class Logging(CrudApp):
    """Prints a line for each call, with one thing done otherwise when `way` names it."""

    def __init__(self, way=""):
        super().__init__()
        self.way, self.out, self.err = way, [], ["notes: starting" if way == "start" else "notes: ready"]

    def call(self, method, path, headers, body):
        came = super().call(method, path, headers, body)
        if not (self.way == "silent" and came.code == 404):
            self.out.append(f"{method} {path.partition('?')[0]} {came.code if self.way != 'status' else 200}")
        shape = "/notes/{id}" if path.startswith("/notes/") else path.partition("?")[0]
        self.err.append(f"at {shape if self.way != 'pattern' else path}")
        if self.way == "more" and method == "DELETE":
            self.err.append(f"deleted row {len(self.out)}")
        return came

    def printed(self):
        return "".join(f"{each}\n" for each in self.out), "".join(f"{each}\n" for each in [*self.err, *(["notes: closed"] if self.way != "stop" else [])])


def played(book, way=""):
    return Session(checking.opened(book), book, Logging(way)).play()


def test_an_app_that_prints_what_its_book_says_is_green(book):
    came = played(book)

    assert (came.findings, came.unsaid, came.never) == ([], {}, [])
    assert {("Starts", ""), ("Stops", "")} <= came.reached


@pytest.mark.parametrize(("way", "entry", "says", "gap"), [
    ("silent", "AnythingElse", "log, out: the book says it prints 'GET /no-such-address 404', and it does not", False),
    ("status", "PostNote", "the book says it prints 'POST /notes 201'", False),
    ("pattern", "GetNote", "log, err: the book says it prints 'at /notes/{id}', and it does not", False),
    ("start", "Starts", "log, err: the book says it prints 'notes: ready', and it does not", False),
    ("stop", "Stops", "'notes: closed'", False),
    ("more", "the log", "log, err: the app prints 'deleted row", True),
])
def test_a_log_that_differs_is_found(book, way, entry, says, gap):
    found = [(each.entry, one.gap) for each in played(book, way).findings for one in each.differences if says in one.text]

    assert (entry, gap) in found


def test_a_log_the_book_leaves_out_is_not_compared_and_says_why(tmp_path):
    folder(joined("crud"), tmp_path / "book")
    came = played(tmp_path / "book", "more")

    assert came.green
    assert came.left["the log of the app"] == "it prints no line while it runs"


class Reads(CrudApp):
    """Takes the title of a new note from standard input."""

    def command(self, words, text="", settings=None):
        self.given = text, settings
        return super().command([*words, text] if words[:2] == ["notes", "add"] and text else words)


def test_standard_input_and_the_environment_are_no_arguments(tmp_path):
    book = replaced(joined("crud"), 'From("argument", name="TITLE",', 'From("input",')
    folder(replaced(book, 'address = "notes add TITLE"', 'address = "notes add"'), tmp_path / "book")
    app = Reads()
    came = Session(checking.opened(tmp_path / "book"), tmp_path / "book", app).play(["AddByCommand"])

    assert came.findings == []
    assert ("AddByCommand", "Created") in came.reached
    assert app.given[0]


def test_named_values_on_standard_input_are_one_object():
    book = checking.opened("tests/layered_books/agent")
    asked = []

    class Guard(CrudApp):
        def command(self, words, text="", settings=None):
            asked.append(text)
            return Came(0)

    Session(book, checking.Path("tests/layered_books/agent"), Guard()).play()

    assert any('"tool_input": {"command"' in each for each in asked)
