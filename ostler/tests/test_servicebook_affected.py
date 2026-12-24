"""What a change of the code reaches, written for a play to select from."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest

from servicebook_notes import CODE, git, opened, told

from ostler.book.cli import main

JOURNEYS = """
    from ostler.book import Journey
    from ..surface.api.notes import ListNotes

    class ReadThemBack(Journey):
        \"\"\"A writer reads back what they wrote.\"\"\"
        def steps(self):
            yield ListNotes.by()

    class LookAway(Journey):
        \"\"\"A writer reads nothing.\"\"\"
        def steps(self):
            yield from ()
    """


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        journeys = artifacts / "services" / "desk" / "notes" / "proving" / "journeys.py"
        journeys.parent.mkdir(parents=True)
        journeys.write_text(dedent(JOURNEYS).lstrip("\n"), encoding="utf-8")
        yield artifacts


def changed(old: str, new: str) -> None:
    Path("app/notes.py").write_text(CODE.replace(old, new), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: change")


def written(out: Path) -> dict[str, Any]:
    return json.loads((out / "notes-affected.json").read_text(encoding="utf-8"))


def test_a_change_selects_the_journeys_that_walk_over_what_it_reaches(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    changed("return newest(2)", "return newest(3)")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    report = written(tmp_path / "out")
    assert (report["plan"], report["by_journey"]) == ("partial", ["ReadThemBack"])
    assert "ListNotes" in report["direct_only"]
    assert f"written: {tmp_path / 'out' / 'notes-affected.json'}" in told(capsys)


FRONT = {
    "service.py": """
        from ostler.book import Entry, Service

        service = Service("front", about="Shows the notes.", app="front", entries=(Entry("api", "http", address="front"),))
        """,
    "pages.py": """
        from ostler.book import Answer, Call, Endpoint, From
        from services.desk.notes.surface.api.notes import ListNotes

        class PassOn(Endpoint):
            \"\"\"Hands the notes to the page.\"\"\"
            route, source = "GET /notes", "front/page.py::notes"
            notes = From(ListNotes)
            def result(notes):
                return notes

        class ShowNotes(Endpoint):
            \"\"\"Draws the notes.\"\"\"
            route, source = "GET /", "front/page.py::draw"
            calls = (Call(PassOn),)
            def result():
                return Answer(200)

        class ShowHelp(Endpoint):
            \"\"\"Draws the help.\"\"\"
            route, source = "GET /help", "front/page.py::help"
            def result():
                return Answer(200)
        """,
    "proving/journeys.py": """
        from ostler.book import Journey
        from services.desk.notes.surface.api.notes import ListNotes
        from ..pages import ShowHelp, ShowNotes

        class LookAtNotes(Journey):
            \"\"\"Somebody looks at the notes.\"\"\"
            def steps(self):
                yield ShowNotes.by()
                yield ListNotes.by()

        class AskForHelp(Journey):
            \"\"\"Somebody asks for help.\"\"\"
            def steps(self):
                yield ShowHelp.by()
        """,
}


@pytest.mark.parametrize(("repository", "file"), [("desk", "front"), ("shop", "shop-front")])
def test_a_change_selects_the_journeys_of_a_book_two_calls_away(
    root: Path, tmp_path: Path, repository: str, file: str,
) -> None:
    for name, text in FRONT.items():
        laid = root / "services" / repository / "front" / name
        laid.parent.mkdir(parents=True, exist_ok=True)
        laid.write_text(dedent(text).lstrip("\n"), encoding="utf-8")
    changed("return newest(2)", "return newest(3)")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    report = json.loads((tmp_path / "out" / f"{file}-affected.json").read_text(encoding="utf-8"))
    assert report["by_journey"] == ["LookAtNotes"]
    [front] = [each for each in written(tmp_path / "out")["dependent_books"] if each["book"].endswith(".front")]
    assert "ShowNotes" in front["only"]
    assert "ListNotes" not in front["only"]


def test_explain_tells_both_ends_of_a_call_that_names_its_class(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name, text in FRONT.items():
        laid = root / "services" / "desk" / "front" / name
        laid.parent.mkdir(parents=True, exist_ok=True)
        laid.write_text(dedent(text).lstrip("\n"), encoding="utf-8")

    assert main(["explain", "services.desk.front", "ShowNotes"]) == 0
    assert "calls      PassOn of services.desk.front" in told(capsys)
    assert main(["explain", "services.desk.front", "PassOn"]) == 0
    assert "called by  ShowNotes of services.desk.front" in told(capsys)


def test_a_book_that_does_not_load_leaves_the_others_selected(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    broken = root / "services" / "shop" / "front" / "service.py"
    broken.parent.mkdir(parents=True)
    broken.write_text("from services.desk.notes import nothing_there\nabout=1\n", encoding="utf-8")
    changed("return newest(2)", "return newest(3)")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    assert written(tmp_path / "out")["by_journey"] == ["ReadThemBack"]
    assert "not read: services.shop.front" in told(capsys)


def test_a_change_no_declaration_names_asks_for_the_whole_book(root: Path, tmp_path: Path) -> None:
    changed("def fetch", "def lonely():\n    return 1\n\n\ndef fetch")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    report = written(tmp_path / "out")
    assert (report["plan"], report["owed"]) == ("whole", ["no declaration names app/notes.py::lonely"])


def test_changed_symbols_batch_matches_single_and_batches_git_blobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index_home: Path) -> None:
    import subprocess
    from ostler.book import codereach, unitstore

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Dev"], check=True)

    def commit_files(files: dict[str, str | None], msg: str) -> str:
        for rel, body in files.items():
            target = repo / rel
            if body is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body, encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", msg], check=True)
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True,
        ).stdout.strip()

    c1 = commit_files({
        "a.py": "def alpha():\n    return 1\n",
        "b.py": "def beta():\n    return 1\n",
        "c.go": "package p\n\nfunc Gamma() int {\n\treturn 1\n}\n",
        "d.py": "def delta():\n    return 1\n",
    }, "c1")
    c2 = commit_files({
        "a.py": "def alpha():\n    return 2\n",
        "d.py": None,
        "e.py": "def epsilon():\n    return 1\n",
    }, "c2")
    c3 = commit_files({
        "a.py": "def alpha():\n    return 3\n",
    }, "c3")

    paths = ["a.py", "b.py", "c.go", "d.py", "e.py"]
    expected = {p: codereach.changed_symbols(str(repo), p, c1, c2) for p in paths}

    blob_calls = 0
    orig_blobs = codereach.blobs

    def spy_blobs(root: str, rev: str, req_paths: list[str]) -> dict[str, bytes]:
        nonlocal blob_calls
        blob_calls += 1
        return orig_blobs(root, rev, req_paths)

    monkeypatch.setattr(codereach, "blobs", spy_blobs)

    unit_cache: dict[tuple[str, bytes], dict[str, list[str]]] = {}
    actual = codereach.changed_symbols_batch(str(repo), paths, c1, c2, unit_cache=unit_cache)
    assert actual == expected
    assert blob_calls == 2

    unit_calls = 0
    orig_read_unit = unitstore.read_unit

    def spy_read_unit(path: str, source: str):
        nonlocal unit_calls
        unit_calls += 1
        return orig_read_unit(path, source)

    monkeypatch.setattr(unitstore, "read_unit", spy_read_unit)
    codereach.changed_symbols_batch(str(repo), ["a.py", "b.py"], c2, c3, unit_cache=unit_cache)
    assert unit_calls == 1


def test_codeunits_refs_of_and_extents_preserve_results_in_linear_time() -> None:
    import time
    from ostler.book import codeunits

    refs = codeunits.refs_of("foo().bar\nitems[0].baz\na.b.c;\n  .qux\nplain()\n")
    assert ("?", "bar") in refs
    assert ("?", "baz") in refs
    assert ("b", "c") in refs
    assert ("a", "b") in refs
    assert ("?", "qux") in refs
    assert ("", "plain") in refs

    go_src = dedent("""\
        package demo

        func First(x int) int {
        \treturn x +
        \t\t1
        }

        func Second(y int) int {
        \treturn y.
        \t\tMethod()
        }
    """)
    unit = codeunits.braced_unit("demo.go", go_src, codeunits.GO)
    assert [s.name for s in unit.symbols if s.name] == ["First", "Second"]
    assert codeunits.extents(go_src, len(go_src.splitlines()), [2, 7]) == [5, 10]

    body = "\n".join(f"\tx = x.Step{i}().Apply({i})" for i in range(38))
    big_src = "package big\n\n" + "\n\n".join(f"func Fn{i}(x int) int {{\n{body}\n\treturn x\n}}" for i in range(50))
    assert len(big_src.splitlines()) > 2000

    t0 = time.process_time()
    big_unit = codeunits.braced_unit("big.go", big_src, codeunits.GO)
    elapsed = time.process_time() - t0
    assert elapsed < 0.5
    assert len([s for s in big_unit.symbols if s.name]) == 50


def test_changes_reaches_indexes_by_path_and_matches_method_suffix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time
    from types import SimpleNamespace
    from typing import Any, cast
    from ostler.servicebook import changes as changes_mod
    from ostler.servicebook.cases import Reader
    from ostler.servicebook.loading import Library
    from ostler.servicebook.words import Action

    class EntryAction(Action):
        """An entry action."""
        source = "api/orders.go::Entry"

    (tmp_path / "services/acme/api").mkdir(parents=True)
    (tmp_path / "services/acme/api/service.py").write_text(
        "from ostler.book import Service\nservice = Service('api', format=1, about='API', app='api')\n",
        encoding="utf-8",
    )
    lib = Library(tmp_path)
    reader = Reader(lib)

    symbols = {
        f"api/file{i}.go::Sym{j}": "x"
        for i in range(50)
        for j in range(4)
    }
    symbols["api/orders.go::OrderService.Build"] = "x"
    symbols["api/orders.go::Helper"] = "x"

    class StubCode:
        def reach(self, path: str, name: str | None) -> SimpleNamespace:
            return SimpleNamespace(symbols=symbols)

    stub_code = cast(Any, StubCode())
    tracker = changes_mod.Changes(reader, [EntryAction], stub_code)

    same_calls = 0
    orig_same = changes_mod.same

    def spy_same(one: str, other: str) -> bool:
        nonlocal same_calls
        same_calls += 1
        return orig_same(one, other)

    monkeypatch.setattr(changes_mod, "same", spy_same)

    assert tracker.reaches(stub_code, "api/orders.go::Entry", "api/orders.go::OrderService.Build") is True
    assert tracker.reaches(stub_code, "api/orders.go::Entry", "api/orders.go::Build") is True
    assert tracker.reaches(stub_code, "api/orders.go::Entry", "api/orders.go::Other.Build") is False
    assert tracker.reaches(stub_code, "api/orders.go::Entry", "api/other.go::Build") is False

    t0 = time.process_time()
    for i in range(10000):
        assert tracker.reaches(stub_code, "api/orders.go::Entry", f"api/unrelated_{i}.go::Fn") is False
    assert time.process_time() - t0 < 0.1
    assert same_calls == 0
