"""Tests for format v1 C3: strict step prediction, expect=, static reader inference, and layered case auto-play."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ostler.servicebook.judging import Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part, Stack
from ostler.servicebook.values import Asked, Mismatch, View
from ostler.servicebook.wire import Said


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _book(tmp_path: Path, repo: str) -> Library:
    root = _write(tmp_path, {
        f"services/{repo}/shared/__init__.py": "format = 1\n",
        f"services/{repo}/infra/service.py": (
            "from ostler.book import Service\n"
            "service = Service('infra', format=1, about='Infra.', app='infra')\n"
        ),
        f"services/{repo}/infra/table.py": (
            "from ostler.book import Resource\n"
            "class TasksTable(Resource):\n"
            "    '''Tasks table.'''\n"
            "    kind = 'table'\n"
            "    source = 'infra/db.tf::tasks'\n"
        ),
        f"services/{repo}/tasks/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('tasks', format=1, about='Tasks.', app='tasks', entries=(Entry('api', 'http', address='tasks'),))\n"
        ),
        f"services/{repo}/tasks/model/task.py": (
            f"from ostler.book import Field, Opaque, Record, State\n"
            f"from services.{repo}.infra.table import TasksTable\n"
            "class Task(Record):\n"
            "    '''One task.'''\n"
            "    id = Opaque()\n"
            "    title = Field(str, least=1, most=20)\n"
            "class StoredTasks(State):\n"
            "    '''Stored tasks.'''\n"
            "    where = TasksTable\n"
            "    each = Task\n"
            "    permitted = ('absent', 'kept')\n"
        ),
        f"services/{repo}/tasks/tasks.py": (
            f"from ostler.book import Action, Answer, Endpoint, From, Gives, Listed, Validate, Writes\n"
            f"from services.{repo}.tasks.model.task import StoredTasks, Task\n"
            "class ListTasksAction(Action):\n"
            "    '''Lists tasks.'''\n"
            "    stored = From(StoredTasks, code='t.py::list')\n"
            "    source = 't.py::list'\n"
            "    def result(stored):\n"
            "        if stored == 'absent':\n"
            "            return Gives('empty')\n"
            "        return Gives('some')\n"
            "class ListTasks(Endpoint):\n"
            "    '''Lists tasks.'''\n"
            "    route = 'GET /tasks'\n"
            "    listed = From(ListTasksAction)\n"
            "    source = 't.py::list'\n"
            "    def result(listed):\n"
            "        if listed == 'empty':\n"
            "            return Answer(200, Listed(Task), name='Empty')\n"
            "        return Answer(200, Listed(Task), name='Some')\n"
            "class CreateTaskAction(Action):\n"
            "    '''Creates a task.'''\n"
            "    stored = From(StoredTasks, code='t.py::create')\n"
            "    valid = Validate({'title': Task.title}, refused=Gives('invalid'), code='t.py::val')\n"
            "    source = 't.py::create'\n"
            "    def result(stored):\n"
            "        _ = stored == 'kept'\n"
            "        return Gives('created', id=Task.id), Writes(StoredTasks, 'kept')\n"
            "class CreateTask(Endpoint):\n"
            "    '''Creates a task.'''\n"
            "    route = 'POST /tasks'\n"
            "    takes = {'title': Task.title}\n"
            "    made = From(CreateTaskAction)\n"
            "    source = 't.py::create'\n"
            "    def result(made):\n"
            "        if made == 'invalid':\n"
            "            return Answer(422, 'invalid', name='Invalid')\n"
            "        return Answer(201, id=made.id, name='Created')\n"
        ),
    })
    return Library(root)


def test_strict_prediction_expect_and_static_reader_inference(tmp_path: Path) -> None:
    library = _book(tmp_path, "acme_c3_a")
    book = library.book("services.acme_c3_a.tasks")
    judge = Judge(library, lambda *a, **k: View(200, ""))

    assert judge.reader_of(book.elements["Task"]) is book.elements["ListTasks"]

    list_op = book.elements["ListTasks"]
    with pytest.raises(Mismatch, match="pass expect="):
        judge.hold(list_op, Asked(None, {}), Said(200, "[]", []), strict=True)

    view = judge.hold(list_op, Asked(None, {}), Said(200, "[]", []), expect="Empty", strict=True)
    assert view.items == []
    assert len(judge.outcomes.seen_rows[id(list_op)]) == 1

    create_op = book.elements["CreateTask"]
    judge.hold(create_op, Asked(None, {"title": "hello"}), Said(201, '{"id":"1"}', {"id": "1"}), strict=True)
    view2 = judge.hold(list_op, Asked(None, {}), Said(200, '[{"id":"1","title":"hello"}]', [{"id": "1", "title": "hello"}]), strict=True)
    assert len(view2.items) == 1


def test_layered_probes_auto_play_cases_and_validate_bounds(tmp_path: Path) -> None:
    library = _book(tmp_path, "acme_c3_b")
    book = library.book("services.acme_c3_b.tasks")
    report = Report(book.module, "local", lambda _: None)
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeStack(Stack):
        def behind(self, address: str) -> Part:
            return Part(address, address, "")

        def calls(self, since: int = 0) -> list[dict[str, Any]]:
            return []

    class FakePlayer(Player):
        def __init__(self) -> None:
            super().__init__(library, FakeStack(tmp_path / "stack.yml", {}, tmp_path, state={"secrets": {}}), report)

        def ask(self, of: Any, actor: Any = None, sends: Any = None, *, account: Any = None, expect: str | None = None, strict: bool = False) -> View:
            calls.append((of.__name__, dict(sends or {})))
            return View(200, "")

        def failure(self, where: str, error: BaseException) -> Any:
            raise error

    class FakePages(Pages):
        def undeclared(self, book: Any) -> Any:
            return iter(())

    player = FakePlayer()
    probes = Probes(player, FakePages(player), book)
    probes.play()
    assert any(name == "CreateTask" and payload.get("title") is None for name, payload in calls)
    assert any(name == "CreateTask" and payload.get("title") == "" for name, payload in calls)
    assert any(name == "CreateTask" and isinstance(payload.get("title"), str) and len(payload["title"]) == 21 for name, payload in calls)
    assert any(name == "ListTasks" for name, _ in calls)
