"""A remote call in the new form: its fields travel in the request message, its proof in the metadata, and its answer is a status word."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from servicebook_desk import LAYERED, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.checking import check
from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report
from ostler.servicebook.wire import heard

GRPCURL = r'''#!{python}
import json, os, re, sys, urllib.error, urllib.request
words = sys.argv[1:]
target, method = words[-2], words[-1]
metadata = {}
for at, word in enumerate(words):
    if word == "-H":
        name, _, value = words[at + 1].partition(": ")
        metadata[name] = re.sub(r"\$\{(\w+)\}", lambda found: os.environ[found[1]], value)
sent = json.loads(sys.stdin.read() or "{}")
with open({log!r}, "a") as log:
    log.write(json.dumps({"words": words, "metadata": metadata, "sent": sent}) + "\n")
call = method.rpartition("/")[2]
route = {"AddNote": ("POST", "/notes"), "ListNotes": ("GET", "/notes"), "DropNote": ("DELETE", "/notes/" + str(sent.get("id")))}[call]
asked = urllib.request.Request("http://" + target + route[1], method=route[0],
                               data=json.dumps(sent).encode() if route[0] == "POST" else None)
try:
    with urllib.request.urlopen(asked) as answer:
        body = answer.read().decode()
    print("Response headers received:\ncontent-type: application/grpc\nx-request-id: r-1\n")
    print("Response contents:\n" + json.dumps(json.loads(body) if body else {{}}, indent=2) + "\n")
    print("Response trailers received:\n(empty)\nSent 1 request and received 1 response")
except urllib.error.HTTPError as refused:
    print("Response headers received:\n(empty)\n\nResponse trailers received:\ncontent-type: application/grpc")
    sys.stderr.write(json.dumps({{"code": {{400: 3, 404: 5}}[refused.code], "message": refused.read().decode(), "details": []}}, indent=2))
    sys.exit(80)
'''

SURFACE = '''
        from ostler.book import Answer, From, Rpc
        from ...business.notes import DropNote, KeepNote, ReadNotes
        from ...model import Note, writer

        class RemoveNote(Rpc):
            """Throws a note away."""
            method = "desk.v1.Notes/DropNote"
            by = writer
            takes = {"id": Note.id}
            dropped = From(DropNote)
            source = "app/notes.py::add"
            def result(dropped):
                if dropped == "not there":
                    return Answer("NOT_FOUND")
                return Answer("OK")

        class AddNote(Rpc):
            """Adds a note, and gives it back with its id."""
            method = "desk.v1.Notes/AddNote"
            by = writer
            takes = {"text": KeepNote.text}
            kept = From(KeepNote)
            source = "app/notes.py::add"
            def result(kept):
                if kept == "nothing said":
                    return Answer("INVALID_ARGUMENT", "text is required")
                if kept == "too much said":
                    return Answer("INVALID_ARGUMENT", "text is too long")
                return Answer("OK", id=kept.id, text=kept.text, metadata={"x-request-id": "<id>"})

        class ListNotes(Rpc):
            """Lists every note."""
            method = "desk.v1.Notes/ListNotes"
            by = writer
            read = From(ReadNotes)
            source = "app/notes.py::listed"
            def result(read):
                return Answer("UNAVAILABLE", "no notes") if read == "no notes" else Answer("OK", notes=read.notes)
        '''

BOOK = {
    **{name: text for name, text in LAYERED.items() if name != "surface/api/notes.py"},
    "service.py": LAYERED["service.py"].replace('Entry("api", "http", address="notes")', 'Entry("rpc", "grpc", address="notes")'),
    "surface/rpc/notes.py": SURFACE,
    "proving/journeys.py": LAYERED["proving/journeys.py"].replace("..surface.api.notes", "..surface.rpc.notes"),
}

OK_OUT = """
Resolved method descriptor:
rpc AddNote ( .notes.v1.AddNoteRequest ) returns ( .notes.v1.Note );

Request metadata to send:
authorization: Bearer good

Response headers received:
content-type: application/grpc
x-request-id: 523dbac3f4074248907482898ad2cb4e

Response contents:
{
  "note_id": "aa26367f",
  "text": "milk"
}

Response trailers received:
(empty)
Sent 1 request and received 1 response
"""
REFUSED_ERR = '{\n  "code": 16,\n  "message": "no valid token",\n  "details": []\n}'


@pytest.fixture
def grpcurl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "bin"
    folder.mkdir()
    log = tmp_path / "grpcurl.log"
    script = folder / "grpcurl"
    script.write_text(GRPCURL.replace("{python}", sys.executable).replace("{log!r}", repr(str(log)))
                      .replace("{{", "{").replace("}}", "}"), encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:{Path(sys.executable).parent}:/usr/bin:/bin")
    return log


def play(root: Path, files: dict[str, str], notes: Notes | None = None) -> Report:
    lay(root, files)
    with alone(), served(notes or Notes()) as address:
        library = Library(root)
        return play_on(desk_stack(root, address), library, library.book(MODULE), ())


def test_a_true_book_of_remote_calls_plays_with_no_finding(tmp_path: Path, grpcurl: Path) -> None:
    report = play(tmp_path, BOOK)

    assert [each.element for each in report.findings] == [], report.text()
    assert report.counts["journeys"] == [3, 3]
    calls = [json.loads(line) for line in grpcurl.read_text().splitlines()]
    assert {each["words"][-1] for each in calls} == {"desk.v1.Notes/AddNote", "desk.v1.Notes/ListNotes", "desk.v1.Notes/DropNote"}
    assert {"text": "buy milk"} in [each["sent"] for each in calls]


def test_a_status_word_the_service_does_not_give_is_a_finding(tmp_path: Path, grpcurl: Path) -> None:
    files = {**BOOK, "surface/rpc/notes.py": SURFACE.replace('"INVALID_ARGUMENT", "text is required"', '"FAILED_PRECONDITION", "text is required"')}

    report = play(tmp_path, files)

    assert any("FAILED_PRECONDITION" in each.book and "INVALID_ARGUMENT" in each.service for each in report.findings), report.text()


def test_metadata_an_answer_names_and_the_service_does_not_send_is_a_finding(tmp_path: Path, grpcurl: Path) -> None:
    files = {**BOOK, "surface/rpc/notes.py": SURFACE.replace('"x-request-id": "<id>"', '"x-trace": "<id>"')}

    report = play(tmp_path, files)

    assert any("x-trace" in each.book and each.service == "sent no x-trace" for each in report.findings), report.text()


@pytest.mark.parametrize(("old", "new", "said"), [
    ('takes = {"text": KeepNote.text}', 'takes = {"text": KeepNote.text, "Authorization": KeepNote.text}',
     "AddNote takes Authorization, which travels beside the request: name it in `metadata`"),
    ('method = "desk.v1.Notes/ListNotes"', 'method = "ListNotes"\n            headers = {}',
     "ListNotes names `headers`, and its kind sends `metadata`"),
    ('method = "desk.v1.Notes/ListNotes"', 'method = "ListNotes"',
     "ListNotes names no method: write `method` as package.Service/Method"),
])
def test_the_check_names_a_part_written_where_it_does_not_travel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, said: str,
) -> None:
    lay(tmp_path, {**BOOK, "surface/rpc/notes.py": SURFACE.replace(old, new)})
    with alone():
        library = Library(tmp_path)
        check(library, library.book(MODULE), lambda library, module: desk_stack(tmp_path, ""), None)

    assert said in capsys.readouterr().out


def test_what_grpcurl_prints_of_an_answer_is_read_as_its_status_reply_and_metadata() -> None:
    said = heard(OK_OUT, "")

    assert (said.code, said.body) == ("OK", {"note_id": "aa26367f", "text": "milk"})
    assert said.beside["x-request-id"] == "523dbac3f4074248907482898ad2cb4e"
    assert "authorization" not in said.beside


def test_what_grpcurl_prints_of_a_refusal_is_read_as_its_status_word_and_message() -> None:
    said = heard("Response headers received:\n(empty)\n", REFUSED_ERR)

    assert (said.code, said.text) == ("UNAUTHENTICATED", "no valid token")


def test_a_signed_in_writer_sends_the_proof_as_bearer_metadata_and_never_on_the_command_line(tmp_path: Path, grpcurl: Path) -> None:
    files = {**BOOK, "model.py": BOOK["model.py"].replace('from ostler.book import Actor, Field, Record', 'from ostler.book import Actor, Field, Record, secret')
             .replace('writer = Actor("writer")', 'writer = Actor("writer", signs_in=secret())')}

    report = play(tmp_path, files)

    assert [each.element for each in report.findings] == [], report.text()
    calls = [json.loads(line) for line in grpcurl.read_text().splitlines()]
    proofs = {each["metadata"].get("authorization", "") for each in calls}
    assert len(proofs) == 1 and next(iter(proofs)).startswith("Bearer ") and len(next(iter(proofs))) > 12
    assert all(next(iter(proofs)).removeprefix("Bearer ") not in " ".join(each["words"]) for each in calls)


def test_a_signed_in_writer_sends_the_proof_as_a_bearer_header_on_the_web(tmp_path: Path) -> None:
    files = {**LAYERED, "model.py": LAYERED["model.py"].replace('from ostler.book import Actor, Field, Record', 'from ostler.book import Actor, Field, Record, secret')
             .replace('writer = Actor("writer")', 'writer = Actor("writer", signs_in=secret())')}
    notes = Notes()

    report = play(tmp_path, files, notes)

    assert [each.element for each in report.findings] == [], report.text()
    assert notes.headers and all(each.get("Authorization", "").startswith("Bearer ") for each in notes.headers)


@pytest.mark.parametrize("contents", ["", 'Response contents:\n{\n  "text": "milk"\n}\n'])
def test_a_call_grpcurl_cuts_at_its_time_limit_is_read_as_one_that_stays_open(contents: str) -> None:
    said = heard(f"Response headers received:\n(empty)\n\n{contents}", '{\n  "code": 4,\n  "message": "context deadline exceeded"\n}')

    assert said.open
