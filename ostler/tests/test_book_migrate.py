"""`ostler book migrate`: it proposes a feature folder for each definition, and a plan it carries out leaves a book that says and plays the same."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from book_todo import edited, run_book

API = "services/api"


def migrate(root: Path, port: int, plan: Path | None = None) -> subprocess.CompletedProcess[str]:
    return run_book(["migrate", "services.api", *(["--plan", str(plan)] if plan else [])], port, cwd=root)


def book(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): path.read_text() for path in sorted((root / "services").rglob("*.py"))}


@pytest.fixture
def plan(root: Path, todo_app: Any, tmp_path: Path) -> Path:
    before = book(root)
    proposed = migrate(root, todo_app.port)
    assert proposed.returncode == 0, proposed.stderr
    assert book(root) == before
    file = tmp_path / "plan.tsv"
    file.write_text(proposed.stdout)
    return file


def test_the_proposal_puts_each_call_its_parts_and_its_journeys_in_one_folder(plan: Path):
    rows = dict(line.split("\t") for line in plan.read_text().splitlines())
    assert rows["endpoints/todos.py::AddTodo"] == "systems/api/add_todo/endpoint.py"
    assert rows["endpoints/shapes.py::STORE"] == "systems/api/set_store/shapes.py"
    assert rows["endpoints/shapes.py::ERROR"] == "systems/api/shapes.py"
    assert rows["journeys/wrong_turns.py::WrongTurns"] == "systems/api/add_todo/journeys.py"
    assert not [source for source in rows if source.startswith(("model/", "service.py", "surface.py"))]


def test_a_migrated_book_plays_green(root: Path, todo_app: Any, plan: Path, tmp_path: Path):
    moved = migrate(root, todo_app.port, plan)
    assert moved.returncode == 0, moved.stderr
    assert "the book says what it said" in moved.stdout
    assert "the text of services/api/endpoints/admin.py has no file now" in moved.stdout
    assert not (root / API / "journeys" / "wrong_turns.py").exists()
    assert "journeys=" not in (root / API / "service.py").read_text()
    played = run_book(["run", "services.api", "--no-stack", "--out", str(tmp_path / "out")], todo_app.port, cwd=root)
    assert played.returncode == 0, played.stdout + played.stderr
    assert "PASS  WrongTurns" in played.stdout


def test_a_plan_that_leaves_a_book_that_does_not_load_puts_every_file_back(root: Path, todo_app: Any, tmp_path: Path):
    before = book(root)
    file = tmp_path / "plan.tsv"
    file.write_text("model/state.py::Serving\tsystems/api/add_todo/state.py\nendpoints/todos.py::AddTodo\tsystems/api/add-todo/endpoint.py\n")
    moved = migrate(root, todo_app.port, file)
    assert moved.returncode == 1
    assert moved.stderr.endswith("every file is as it was\n")
    assert book(root) == before


def test_a_name_read_through_its_module_is_refused_with_the_line_to_change(root: Path, todo_app: Any, tmp_path: Path):
    edited(root, f"{API}/people.py", "from ostler.book import Actor\n",
           "from ostler.book import Actor\n\nfrom . import fixtures\n\nMAKES = fixtures.blank_title\n")
    file = tmp_path / "plan.tsv"
    file.write_text("fixtures/todo.py::blank_title\tsystems/api/add_todo/fixtures.py\n")
    moved = migrate(root, todo_app.port, file)
    assert moved.returncode == 1, moved.stdout
    assert "services/api/people.py:" in moved.stderr and "fixtures.blank_title" in moved.stderr


def test_an_entry_that_draws_a_random_id_does_not_stop_a_migration(root: Path, todo_app: Any, plan: Path):
    calls = f"{API}/endpoints/todos.py"
    edited(root, calls, "from ostler.book import", "import uuid\n\nfrom ostler.book import")
    edited(root, calls, 'does = "Creates one todo;', 'does = uuid.uuid4().hex + "Creates one todo;')
    moved = migrate(root, todo_app.port, plan)
    assert moved.returncode == 0, moved.stderr
