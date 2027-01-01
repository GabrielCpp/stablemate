import json
import subprocess

import pytest

from layered_breaks import BOOKS
from layered_crud_app import CrudApp
from layered_stack import MODULE
from ostler import words
from ostler.book.cli import main
from ostler.layered import checking
from ostler.layered.play.beside import beside, made, rules
from ostler.layered.play.calling import Came
from ostler.layered.play.unrun import unrun

LCOV = "TN:\nSF:/src/api/notes.py\nDA:1,3\nDA:2,0\nDA:3,0\nDA:5,0\nend_of_record\nSF:/src/api/notes.py\nDA:5,1\nend_of_record\n"
GO = "mode: count\nacme.example/notes/api/notes.go:1.10,3.2 1 4\nacme.example/notes/api/notes.go:3.2,5.3 2 0\n"


@pytest.fixture
def code(tmp_path, monkeypatch):
    """The checkout of the app, which holds one file the play runs and one it never loads."""
    repo = tmp_path / "app"
    (repo / "api").mkdir(parents=True)
    (repo / "api/notes.py").write_text("def read():\n    return 1\n")
    (repo / "api/old.py").write_text("def old():\n    return 2\n")
    for git_args in (["init", "-q"], ["add", "."], ["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "chore: start"]):
        subprocess.run(["git", *git_args], cwd=repo, check=True)
    monkeypatch.chdir(repo)


@pytest.mark.parametrize(("text", "files", "left"), [
    (LCOV, ["api/notes.py", "api/old.py"], {"api/notes.py": "2-3", "api/old.py": "no line known"}),
    (LCOV.replace("/src/api/", ""), ["api/notes.py"], {"api/notes.py": "2-3"}),
    (GO, ["api/notes.go"], {"api/notes.go": "4-5"}),
])
def test_the_lines_nothing_ran_are_named_by_the_file_of_the_checkout(text, files, left):
    assert unrun(text, files) == left


def test_a_play_lists_the_code_no_step_ran_and_keeps_it(on_a_stack, code, capsys, tmp_path):
    on_a_stack(CrudApp(), coverage=lambda _: Came(0, LCOV))

    assert main(["run", MODULE, "--out", str(tmp_path / "out")]) == 0
    assert "not run      api/notes.py: 2-3" in capsys.readouterr().out
    assert (tmp_path / "out/crud-not-run.txt").read_text() == "api/notes.py: 2-3\napi/old.py: no line known\n"


@pytest.mark.parametrize(("came", "says"), [(Came(1, "", "no data"), "no data"), (Came(0, "TOTAL 80%"), "prints no lcov")])
def test_a_coverage_tool_that_tells_nothing_keeps_the_play_red(on_a_stack, code, capsys, came, says):
    on_a_stack(CrudApp(), coverage=lambda _: came)

    assert main(["run", MODULE]) == 1
    assert says in capsys.readouterr().out


def works_out(strips):
    """The app's own code behind the one rule of the book."""

    def answered(text):
        asked = [json.loads(line) for line in text.splitlines()]
        return Came(0, "".join(json.dumps({"gives": strips(each["inputs"][0])} if each["rule"] == "trimmed" else {"unknown": True}) + "\n" for each in asked))

    return answered


def test_a_rule_that_gives_what_the_code_gives_is_green(on_a_stack, capsys):
    on_a_stack(CrudApp(), works_out=works_out(str.strip))

    assert main(["run", MODULE]) == 0


def test_a_rule_that_differs_from_the_code_is_shown_on_its_shortest_input(on_a_stack, capsys):
    on_a_stack(CrudApp(), works_out=works_out(lambda text: text.strip(" ")))

    assert main(["run", MODULE]) == 1
    said = capsys.readouterr().out
    assert "Wrong  trimmed" in said and "the book gives '', the app's code gives" in said


def test_a_program_that_loses_a_line_is_told(on_a_stack, capsys):
    on_a_stack(CrudApp(), works_out=lambda text: Came(0, "{}\n"))

    assert main(["run", MODULE]) == 1
    assert "gave 1 lines" in capsys.readouterr().out


@pytest.mark.parametrize("book", ["crud", "library", "game", "maps", "studio", "ticket", "lender", "match"])
def test_every_rule_of_the_sample_books_gets_many_inputs_the_same_each_time(book):
    for rule in rules(checking.opened(BOOKS / book)).values():
        assert made(rule, 50) == made(rule, 50)
        assert len(made(rule, 50)) >= len(rule.examples)


def test_made_scales_small_ints_and_handles_default_parameters():
    @words.rule(((0, 0), 0), ((1, 3), 4), ((2,), 2))
    def small_count(seed: int, count: int = 0) -> int:
        return seed + count

    inputs = made(small_count, 200)
    assert len(inputs) >= 3
    assert all(abs(n) <= 100 for given in inputs for n in given)


def test_beside_skips_fuzzing_unknown_rules_and_bounds_slow_rules(monkeypatch):
    monkeypatch.setattr("ostler.layered.play.beside.RULE_BUDGET", 0.05)

    @words.rule(((1,), 1), ((2,), 2))
    def unknown_rule(n: int) -> int:
        return n

    @words.rule(((1,), 1))
    def slow_rule(n: int) -> int:
        try:
            if n != 1:
                total = 0
                while True:
                    total += 1
            return n
        except Exception:
            return -1

    @words.rule(((b"a",), b"a"))
    def unserializable_rule(raw: bytes) -> bytes:
        return raw

    batches: list[list[dict]] = []

    def ask(payload: str) -> str:
        items = [json.loads(line) for line in payload.splitlines()]
        batches.append(items)
        out = []
        for item in items:
            if item["rule"] == "unknown_rule":
                out.append(json.dumps({"unknown": True}))
            else:
                out.append(json.dumps({"gives": item["inputs"][0]}))
        return "\n".join(out) + "\n"

    left: dict[str, str] = {}
    found = list(beside({"unknown_rule": unknown_rule, "slow_rule": slow_rule, "unserializable_rule": unserializable_rule}, ask, left))
    assert found == []
    assert "unknown_rule, beside the app's code" in left
    assert len(batches) == 1
    assert {item["rule"] for item in batches[0]} == {"unknown_rule", "slow_rule"}
