"""`ostler.book.godecisions` and `ostler.book.gocover`: the decisions a todo service's Go handler takes, the inputs each
reads, and what the book's rules and actions leave unread."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ostler.book import App
from ostler.book.cli import cmd_missing
from ostler.book.decisioncover import Reads
from ostler.book.gocover import action_reads, endpoint_findings, endpoint_lines
from ostler.book.godecisions import reading

pytest.importorskip("tree_sitter_language_pack")

FIXTURE = Path(__file__).parent / "fixtures" / "todo_service_go"
M = "example.com/todo"
HANDLER = "cmd/todo/app/todos.go"
GRAPH = [
    f"(*{M}/cmd/todo/app.Server).UpdateTodo\t{M}/pkg/policy.CanEdit\tstatic function call from todos.go:27:19\t/r/{HANDLER}:27:19",
    f"{M}/cmd/todo.main\t{M}/cmd/todo.wiring\tstatic function call from main.go:10:5\t/r/cmd/todo/main.go:10:5",
    f"(*{M}/cmd/todo/app.Server).UpdateTodo\t(*{M}/pkg/store.Memory).GetTodo\tdynamic method call from todos.go:21:30\t/r/{HANDLER}:21:30",
]


@dataclass
class Update:
    id: str = ""
    label: str = ""

    def set(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)


class Todos:
    def __init__(self) -> None:
        self.todos: dict[str, str] = {}
        self.flag = lambda flag, by: "on"


LABELS = SimpleNamespace(key="todo-labels")
GONE = SimpleNamespace(broken_when=lambda a, s, by: a.id not in s.todos, does=None)


class Edit:
    accept = Update
    source = ()
    rules = (GONE,)

    @staticmethod
    def reduce(a: Update, s: Todos, by: Any) -> None:
        if s.flag(LABELS, by) == "on" and by.is_admin:
            a.label = a.label.strip()


def body(*names: str) -> SimpleNamespace:
    return SimpleNamespace(fields={n: object() for n in names})


def update_todo(*fields: str, source: tuple[str, ...] = ()) -> Any:
    return SimpleNamespace(__name__="UpdateTodo", source=(f"{HANDLER}::Server.UpdateTodo", *source), carries=Edit, method="POST", path="/todos",
                           body=body(*fields), params=body(), query=None)


@pytest.fixture
def app(tmp_path: Path, monkeypatch) -> Path:
    root = tmp_path / "todo-service"
    shutil.copytree(FIXTURE, root)
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--quiet", "-m", "init"], check=True)
    for target in ("ostler.book.gocover.call_graph", "ostler.book.publishes.call_graph"):
        monkeypatch.setattr(target, lambda app_root, roots: (list(GRAPH), ""))
    return root


def found(app: Path) -> Any:
    return reading(str(app), [(HANDLER, "UpdateTodo")], ("BoolVariation",), GRAPH)


def inputs(app: Path) -> dict[str, set[tuple[str, ...]]]:
    out: dict[str, set[tuple[str, ...]]] = {}
    for d in found(app).decisions:
        out.setdefault(d.path, set()).add(d.inputs)
    return out


def test_a_branch_that_sets_a_response_field_reads_its_flag(app):
    assert ("flag:todo-labels",) in inputs(app)[HANDLER]


def test_a_branch_that_sends_reads_a_field_of_the_stored_record(app):
    assert ("field:Todo.Done",) in inputs(app)[HANDLER]


def test_a_branch_that_changes_the_status_reads_the_answer_of_the_port(app):
    assert ("port:store.GetTodo",) in inputs(app)[HANDLER]


def test_a_plain_error_pass_through_is_not_a_decision(app):
    lines = {d.line for d in found(app).decisions if d.path == HANDLER}
    source = (app / HANDLER).read_text().splitlines()
    first = next(i + 1 for i, line in enumerate(source) if line.strip() == "if err != nil {")
    last = next(i + 1 for i, line in enumerate(source) if "s.store.PutTodo" in line)
    packaged = {i + 1 for i, line in enumerate(source) if "errors.Is(" in line or "policy.CanEdit(" in line}
    assert not lines & ({first, last} | packaged)
    assert len(lines) == 3


def test_a_branch_that_only_logs_is_not_a_decision(app):
    assert all("request:note" not in d.inputs for d in found(app).decisions)


def test_a_call_is_followed_into_a_shared_package_and_reads_the_caller_and_membership(app):
    shared = inputs(app)["pkg/policy/policy.go"]
    assert ("caller:IsAdmin",) in shared
    assert ("member:field:todo.ListId in caller:ListIds",) in shared
    assert ("class:todo.Kind in sharedKinds",) in shared


def test_a_wiring_function_an_endpoint_names_is_not_a_handler(app):
    wired = reading(str(app), [(HANDLER, "UpdateTodo"), ("cmd/todo/main.go", "main")], ("BoolVariation",), GRAPH)
    assert not any(d.path == "cmd/todo/main.go" for d in wired.decisions)
    assert {d.path for d in wired.decisions} == set(inputs(app))


def test_a_package_level_call_with_no_request_or_flag_input_is_not_an_input(app):
    archived = reading(str(app), [("cmd/todo/app/archive.go", "ArchiveTodo")], ("BoolVariation",), [])
    assert sorted(d.inputs for d in archived.decisions) == [("request:reason",), ("request:reason",)]


def test_the_walk_stops_at_a_port(app):
    assert not any(path.startswith("pkg/store") for path in inputs(app))


def test_without_a_call_graph_only_the_handler_is_read(app):
    alone = reading(str(app), [(HANDLER, "UpdateTodo")], ("BoolVariation",), [])
    assert {d.path for d in alone.decisions} == {HANDLER}


def test_the_request_fields_the_code_reads_are_named_with_their_line(app):
    assert set(found(app).requests) == {"id", "note", "label"}
    assert found(app).requests["note"][1:] == (HANDLER, 31)


def test_the_traced_reads_of_an_action_cover_what_its_rules_and_reduce_read():
    reads = action_reads(Edit, [Todos()])
    assert reads.flags == {"todo-labels"}
    assert reads.covers("caller:IsAdmin") and reads.covers("request:id") and reads.covers("port:store.GetTodo")
    assert not reads.covers("caller:ListIds") and not reads.covers("field:Todo.Done")


def test_a_membership_of_the_caller_is_covered_when_both_parts_are():
    reads = Reads(caller={"listids"}, fields={"listid"})
    assert reads.covers("member:field:todo.ListId in caller:ListIds")
    assert not Reads(caller={"listids"}).covers("member:field:todo.ListId in caller:ListIds")


def service(*fields: str, source: tuple[str, ...] = ()) -> Any:
    axes = SimpleNamespace(today=date(2026, 1, 1), scenes=(SimpleNamespace(arrange=lambda model: model),))
    return SimpleNamespace(name="todo", dependencies=(), endpoints=(update_todo(*fields, source=source),), records=(), screens=(), routers=(), runtimes=(), resources=(),
                           interactions=(), outside=(), matrices=(axes,), new_model=lambda today: Todos(), environments={"local": SimpleNamespace(delivery=None)},
                           app=App(roots=("cmd/todo",), verified="VERIFIED", flag_readers=("BoolVariation",)), documentation=None)


def test_the_gaps_are_the_inputs_no_rule_or_action_reads(app):
    gaps, _ = endpoint_findings(service("id", "label", "note"), str(app))
    assert {g.input for g in gaps} == {"field:Todo.Done", "member:field:todo.ListId in caller:ListIds", "class:todo.Kind in sharedKinds"}
    assert {g.screen for g in gaps} == {"UpdateTodo"}


def test_the_gaps_leave_out_the_wiring_an_endpoint_names(app):
    gaps, _ = endpoint_findings(service("id", "label", "note", source=("cmd/todo/main.go::main",)), str(app))
    assert not any(g.path == "cmd/todo/main.go" for g in gaps)
    assert {g.input for g in gaps} == {"field:Todo.Done", "member:field:todo.ListId in caller:ListIds", "class:todo.Kind in sharedKinds"}


def test_a_field_the_code_reads_and_the_book_omits_is_a_finding_and_so_is_the_reverse(app):
    _, disputes = endpoint_findings(service("id", "label", "priority"), str(app))
    assert [(d.field, d.code) for d in disputes] == [("priority", False), ("note", True)]
    lines = endpoint_lines([], disputes)
    assert lines[0].endswith("## Request fields the code and the book's request disagree on")
    assert f"- UpdateTodo: note is read at {HANDLER}:31 and the book's request omits it" in lines
    assert "- UpdateTodo: priority is in the book's request and no code reads it" in lines


def test_missing_prints_both_sections_and_leaves_the_exit_code(app, capsys, monkeypatch):
    arguments = argparse.Namespace(app=str(app), under=[], files=False)
    with monkeypatch.context() as quiet:
        quiet.setattr("ostler.book.cli.endpoint_findings", lambda service, root: ([], []))
        before = cmd_missing(service("id", "label", "priority"), arguments)
    assert "disagree on" not in capsys.readouterr().out
    code = cmd_missing(service("id", "label", "priority"), arguments)
    out = capsys.readouterr().out
    assert "## Inputs an endpoint decides on that the book does not model" in out
    assert "- UpdateTodo: class:todo.Kind in sharedKinds at pkg/policy/policy.go:" in out
    assert "## Request fields the code and the book's request disagree on" in out
    assert code == before
