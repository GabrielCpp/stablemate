import json
import shutil

import pytest

from book_fakes import code_repo, commit_files, git
from layered_breaks import BOOKS
from ostler.book.cli import main

GUEST = "services.acme.small"
APP = {
    "app/sign.py": "from app.store import put\n\ndef sign(name):\n    return put(name.strip())\n",
    "app/show.py": "from app.store import rows\n\ndef show():\n    return rows()\n",
    "app/store.py": "ROOT = 'guests'\n\ndef put(name):\n    return name\n\ndef rows():\n    return []\n",
    "app/usage.py": "def usage():\n    return 'usage'\n",
    "tools/release.py": "def release():\n    return 1\n",
}
SOURCES = """under  app/
core/list_guests.py  app/show.py::show
core/sign_book.py  app/sign.py::sign
entries/anything_else.py  app/usage.py::usage
entries/read.py  app/show.py::show
entries/sign.py  app/sign.py::sign
places/add_line.py  app/store.py::put
places/guest_file.py  app/store.py::ROOT
places/read_lines.py  app/store.py::rows
values/guest.py  app/sign.py::sign
"""


@pytest.fixture
def desk(tmp_path, monkeypatch):
    book = tmp_path / "books" / "services" / "acme" / "small"
    shutil.copytree(BOOKS / "small", book, ignore=shutil.ignore_patterns("__pycache__"))
    (book / "captures").mkdir()
    for name in ("guests.txt", "none.txt"):
        (book / "captures" / name).write_text("")
    (book / "SOURCES").write_text(SOURCES)
    app = tmp_path / "acme"
    base = code_repo(app, APP)
    for module in ("cli", "index"):
        monkeypatch.setattr(f"ostler.book.{module}.book_root", lambda _: str(tmp_path / "books"))
    monkeypatch.chdir(app)
    return Desk(book, app, base)


class Desk:
    def __init__(self, book, app, base):
        self.book, self.app, self.base = book, app, base

    def run(self, verb, *words):
        return main([verb, GUEST, *words])

    def on_app(self, verb, *words):
        return self.run(verb, *words, "--app", str(self.app))

    def edit(self, path, old, new, message="change"):
        return commit_files(self.app, {path: (self.app / path).read_text().replace(old, new)}, message)

    def affected(self, *words):
        out = self.book.parent / "out"
        assert self.on_app("affected", *words, "--out", str(out)) == 0
        return json.loads((out / "small-affected.json").read_text())


def test_a_stamped_book_is_current_until_the_code_of_a_line_changes(desk, capsys):
    assert desk.on_app("stale") == 1
    assert "app/sign.py::sign was never read" in capsys.readouterr().out
    assert desk.on_app("stamp") == 0
    assert desk.on_app("stale") == desk.on_app("check") == desk.on_app("verified") == 0
    capsys.readouterr()

    desk.edit("app/show.py", "return rows()", "return rows()[:9]")

    assert desk.on_app("stale") == 1
    said = capsys.readouterr().out
    assert "core/list_guests.py: app/show.py::show changed" in said
    assert "sign" not in said


def test_a_line_stops_at_code_that_another_line_names(desk, capsys):
    desk.on_app("stamp")
    desk.edit("app/store.py", "return name", "return name.lower()")
    capsys.readouterr()

    assert desk.on_app("stale") == 1
    said = capsys.readouterr().out
    assert "places/add_line.py: app/store.py::put changed" in said
    assert "sign_book" not in said


def test_a_new_line_for_a_shared_helper_leaves_the_other_lines_read(desk, capsys):
    kept = desk.book / "SOURCES"
    kept.write_text(SOURCES.replace("app/store.py::put", "app/usage.py::usage"))
    desk.on_app("stamp")
    kept.write_text(kept.read_text() + "places/add_line.py  app/store.py::put\n")
    capsys.readouterr()

    assert desk.on_app("stale") == 1
    assert "1 to fix" in capsys.readouterr().out
    assert desk.on_app("stamp", "AddLine") == 0
    assert desk.on_app("stale") == 0


def test_stamp_of_one_item_leaves_the_others_to_read(desk, capsys):
    assert desk.on_app("stamp", "Sign") == 0
    said = (desk.book / "SOURCES").read_text().splitlines()

    assert [line.split()[0] for line in said if len(line.split()) == 3] == ["entries/sign.py"]
    assert desk.on_app("stamp", "Nobody") == 2


def test_missing_names_the_file_no_line_says_or_reaches(desk, capsys):
    assert desk.on_app("missing") == 0
    commit_files(desk.app, {"app/mail.py": "def send():\n    return 1\n"})

    assert desk.on_app("missing") == 1
    assert "## Files no element names\n- app/mail.py\n" in capsys.readouterr().out

    with (desk.book / "SOURCES").open("a") as kept:
        kept.write("leave  app/mail.py  no command starts it\n")
    assert desk.on_app("missing") == 0
    assert "- app/mail.py: 1 files" in capsys.readouterr().out


@pytest.mark.parametrize(("line", "said"), [
    ("core/gone.py  app/sign.py::sign", "SOURCES names core/gone.py, and the book holds no such file"),
    ("leave  app/mail.py", "SOURCES line 11 is no `book file, code, mark`"),
])
def test_check_refuses_a_line_that_says_nothing(desk, capsys, line, said):
    (desk.book / "SOURCES").write_text(SOURCES + line + "\n")

    assert desk.run("check") == 1
    assert said in capsys.readouterr().out


def test_check_asks_for_the_code_of_each_file_of_the_book(desk, capsys):
    (desk.book / "SOURCES").write_text(SOURCES.replace("values/guest.py  app/sign.py::sign\n", ""))

    assert desk.run("check") == 1
    assert "values/guest.py has no line in SOURCES" in capsys.readouterr().out


def test_affected_plays_the_entries_the_changed_code_reaches(desk):
    desk.edit("app/show.py", "return rows()", "return rows()[:9]")

    report = desk.affected("--since", desk.base)

    assert (report["plan"], report["only"], report["uncovered"]) == ("partial", ["Read"], [])
    assert report["diff"]["app_files"] == 1


def test_affected_names_a_new_function_that_no_line_reaches(desk):
    desk.edit("app/show.py", "def show", "def count():\n    return 3\n\ndef show")

    assert desk.affected("--since", desk.base)["uncovered"] == [{"path": "app/show.py", "function": "count"}]


def test_affected_leaves_out_code_outside_the_book(desk):
    desk.edit("tools/release.py", "return 1", "return 2")

    assert desk.affected("--since", desk.base)["plan"] == "none"


def test_affected_is_whole_with_no_start_to_compare_with(desk):
    assert desk.affected()["plan"] == "whole"


def test_affected_reads_what_a_story_changed_in_the_book(desk):
    top = desk.book.parents[2]
    git(top, "init", "--quiet")
    git(top, "add", ".")
    git(top, "commit", "--quiet", "-m", "base")
    at = "services/acme/small/entries/read.py"
    commit_files(top, {at: (top / at).read_text().replace("Nobody yet.", "No guest yet.")}, "book\n\nStory: ACME-1")
    desk.edit("app/usage.py", "'usage'", "'usage: guest'", "code\n\nStory: ACME-1")

    report = desk.affected("--story", "ACME-1")

    assert sorted(report["only"]) == ["AnythingElse", "Read"]
    assert report["diff"] == {"app_files": 1, "book_files": 1}


def test_affected_is_whole_for_a_story_that_wrote_the_book(desk):
    top = desk.book.parents[2]
    code_repo(top / "x", {"a": "a"})
    shutil.move(top / "x" / ".git", top / ".git")
    git(top, "add", "services")
    git(top, "commit", "--quiet", "-m", "book\n\nStory: ACME-1")
    desk.edit("app/usage.py", "'usage'", "'usage: guest'", "code\n\nStory: ACME-1")

    assert desk.affected("--story", "ACME-1")["plan"] == "whole"


def test_a_helper_most_entries_meet_is_played_once_for_each_kind():
    from ostler.layered import replaying

    graph = replaying.graph(BOOKS / "small")
    blamed = {"Sign": ["x"], "Read": ["x"], "AnythingElse": ["x"]}

    assert replaying.sampled(graph, blamed) == {"Sign": ["x", "stands for 3 of its kind"]}
    assert replaying.sampled(graph, {"Read": ["x"]}) == {"Read": ["x"]}


def test_explain_tells_an_item_with_its_users_and_its_code(desk, capsys):
    assert desk.run("explain", "ListGuests") == 0
    said = capsys.readouterr().out

    assert "class ListGuests(Core):" in said
    assert "used by: Read" in said
    assert "code: app/show.py::show" in said
    assert desk.run("explain", "trimmed") == 0
    assert '@rule((("  Ana ",), "Ana"), (("  ",), ""))' in capsys.readouterr().out
    assert desk.run("explain", "ListGuest") == 2
    assert "It has ListGuests" in capsys.readouterr().err


@pytest.mark.parametrize(
    "book, name, said",
    [
        ("ticket", "TicketPage", ["leads to", "box · key Enter", "runs RenameTicket", "read back: Ticket.title", "no answer: Before", "after restart:"]),
        ("notes", "PostNote", ["chains", "POST /notes  ->  GET /notes/{id}", "by Note.id from Created: Found, Note.title as sent"]),
    ],
)
def test_explain_tells_what_follows_from_the_three_layers(desk, capsys, book, name, said):
    shutil.copytree(BOOKS / book, desk.book.parent / book)
    assert main(["explain", f"services.acme.{book}", name]) == 0
    told = capsys.readouterr().out
    assert [each for each in said if each not in told] == []


def test_search_finds_an_item_and_a_page_of_the_book(desk, capsys):
    (desk.book / "decisions").mkdir()
    (desk.book / "decisions" / "short-names.md").write_text("# Names stay short\n\nThe card holds 40 letters.\n")

    assert desk.run("index") == 0
    assert main(["search", "Welcomed", "--service", GUEST]) == 0
    said = capsys.readouterr().out
    assert "SignBook" in said
    assert main(["search", "letters", "--service", GUEST, "--kind", "decision"]) == 0
    assert "short-names" in capsys.readouterr().out


def test_decisions_name_what_no_decision_explains(desk, capsys):
    assert desk.run("decisions", "--unexplained", "--kind", "endpoint") == 0
    assert capsys.readouterr().out.split() == ["AnythingElse", "Read", "Sign"]


def test_check_with_no_book_named_reads_every_book_of_the_repository(desk, capsys):
    shutil.copytree(desk.book, desk.book.parent / "other")
    (desk.book.parent / "other" / "SOURCES").write_text("core/gone.py  app/sign.py\n")

    assert main(["check"]) == 1
    said = capsys.readouterr().out
    assert "services.acme.small: clean" in said
    assert "services.acme.other: SOURCES names core/gone.py" in said


def test_run_refuses_words_of_the_older_books(desk, capsys):
    assert desk.run("run", "--journey", "Guest") == 2
    assert "Name its entries with --only" in capsys.readouterr().err


def test_a_layered_book_plays_on_its_own_stack_only(desk, capsys):
    assert desk.run("run", "--env", "staging") == 2
    assert "plays on its own empty stack" in capsys.readouterr().err


def test_a_command_of_the_older_books_is_refused_by_name(desk, capsys):
    assert main(["cases", "services.acme.small"]) == 2
    assert "has no `cases`" in capsys.readouterr().err


def test_stale_under_a_story_reports_gone_pointers_and_ignores_unrelated_drift(desk, capsys):
    assert desk.on_app("stamp") == 0
    desk.edit("app/usage.py", "'usage'", "'usage drifted'", "prior drift")
    commit_files(desk.app, {"app/extra.py": "def extra():\n    return 1\n"}, "prior unnamed")
    desk.edit("app/show.py", "return rows()", "return rows()[:5]", "story change\n\nStory: ACME-1")
    kept = desk.book / "SOURCES"
    original = kept.read_text()
    kept.write_text(original.replace("app/sign.py::sign", "app/sign.py::removed", 1))
    capsys.readouterr()

    assert desk.on_app("stale", "--story", "ACME-1") == 1
    said = capsys.readouterr().out
    assert "app/sign.py::removed names no code" in said
    assert "app/show.py::show changed" in said
    assert "app/usage.py" not in said
    assert "app/extra.py" not in said

    kept.write_text(original)
    assert desk.on_app("stamp", "ListGuests", "Read") == 0
    capsys.readouterr()
    assert desk.on_app("stale", "--story", "ACME-1") == 0
    assert "clean" in capsys.readouterr().out
