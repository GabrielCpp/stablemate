"""Reading the platform statements back: `Unseen` on them, `search`, `explain` and `book system`."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book import Because, BookError, Service, Unseen
from ostler.book.cli import main
from ostler.book.search import cmd_explain, items

INFRA = "services.infra"


def _service(module: str) -> Service[Any]:
    return importlib.import_module(f"{module}.service").service


def _elements() -> Any:
    return importlib.import_module("services.infra.elements")


@pytest.mark.parametrize("name", ["Gateway", "TodoRuntime", "Uploads"])
def test_unseen_accepts_not_deployed_for_a_router_a_runtime_and_a_resource(root: Path, name: str):
    element = getattr(_elements(), name)
    unseen = Unseen(element, Because.NOT_DEPLOYED, "no environment deploys it")
    assert unseen.name == name and unseen.because is Because.NOT_DEPLOYED and unseen.item == ""


@pytest.mark.parametrize("because", [Because.RUNTIME, Because.OUTSIDE, Because.NO_ACCOUNT, Because.TEST_HOOK])
def test_unseen_refuses_every_other_reason_for_a_router_a_runtime_and_a_resource(root: Path, because: Because):
    for name in ("Gateway", "TodoRuntime", "Uploads"):
        with pytest.raises(BookError, match="NOT_DEPLOYED"):
            Unseen(getattr(_elements(), name), because, "why")


def test_unseen_refuses_not_deployed_for_an_endpoint(root: Path):
    endpoint = importlib.import_module("services.api.endpoints").AddTodo
    with pytest.raises(BookError, match="NOT_DEPLOYED"):
        Unseen(endpoint, "401", Because.NOT_DEPLOYED, "why")


def test_unseen_refuses_not_deployed_for_a_scene(root: Path):
    scene = _service("services.api").matrices[0].scenes[0]
    with pytest.raises(BookError, match="NOT_DEPLOYED"):
        Unseen(scene, Because.NOT_DEPLOYED, "why")


def test_unseen_of_a_platform_element_takes_no_item(root: Path):
    with pytest.raises(BookError, match="takes no item"):
        Unseen(_elements().Uploads, "401", Because.NOT_DEPLOYED, "why")


def test_the_search_index_holds_a_runtime_and_a_resource_with_their_grants_and_sources(root: Path):
    held = {item.kind: item for item in items(_service(INFRA), INFRA) if item.name in ("Uploads", "TodoRuntime")}
    assert set(held) == {"resource", "runtime"}
    assert "grant: ApiAccount roles/storage.objectAdmin" in held["resource"].lines
    assert "grant: ReportReader roles/storage.objectViewer within reports/" in held["resource"].lines
    assert "source: app.py" in held["resource"].lines
    assert "grant: allUsers roles/run.invoker" in held["runtime"].lines


def _explain(name: str, capsys: pytest.CaptureFixture[str], module: str = INFRA) -> str:
    cmd_explain(_service(module), SimpleNamespace(name=name, service=module))
    return capsys.readouterr().out


def test_explain_a_resource_and_a_runtime_print_their_description_and_sources(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("Uploads", capsys)
    assert "The bucket the todo API keeps uploads in." in out and "grant: ApiAccount roles/storage.objectAdmin" in out and "source: app.py" in out
    out = _explain("TodoRuntime", capsys)
    assert "runs as: ApiAccount" in out and "reaches: Uploads" in out


def test_explain_an_endpoint_lists_the_resource_that_sends_it_a_request_under_asked_by(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("FindTodos", capsys, "services.api")
    assert "asked by:" in out and "services.infra:Nightly" in out


def test_a_decision_may_name_a_runtime_and_a_resource_and_explain_prints_it(root: Path, capsys: pytest.CaptureFixture[str]):
    from ostler.book.check import check

    (root / "services" / "infra" / "decisions").mkdir()
    (root / "services" / "infra" / "decisions" / "uploads.md").write_text("story: none\ndate: 2026-01-01\nelements: Uploads, TodoRuntime\n\nThe api reads and writes uploads.\n")
    assert [f for f in check(_service(INFRA), INFRA) if f.name == "decision uploads"] == []
    assert "The api reads and writes uploads." in _explain("Uploads", capsys)


def test_system_prints_the_routers_then_the_runtimes_the_resources_with_their_grants_and_the_schedules_link(root: Path, capsys: pytest.CaptureFixture[str]):
    assert main(["system", INFRA]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:3] == ["router services.infra:Gateway at front", "  /api/** -> api (drops /api)", "  /digest/** -> digest"]
    assert "runtime services.infra:TodoRuntime at api (acme-api-{stage})" in lines
    assert "resource services.infra:Uploads bucket (acme-uploads-{stage})" in lines
    at = lines.index("resource services.infra:Uploads bucket (acme-uploads-{stage})")
    assert lines[at + 1:at + 3] == ["  grant ApiAccount roles/storage.objectAdmin", "  grant ReportReader roles/storage.objectViewer within reports/"]
    assert "link services.infra:Nightly GET /todos -> services.api:ReadTodo, services.api:FindTodos" in lines
    assert max(i for i, line in enumerate(lines) if line.startswith("router")) < lines.index("runtime services.infra:TodoRuntime at api (acme-api-{stage})")


def test_system_json_names_the_runtimes_and_the_resources_with_every_stated_field(root: Path, capsys: pytest.CaptureFixture[str]):
    assert main(["system", INFRA, "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert set(said) == {"routers", "runtimes", "resources", "links", "open", "edges", "books", "disconnected"}
    [todo] = [r for r in said["runtimes"] if r["runtime"] == "services.infra:TodoRuntime"]
    assert todo == {"runtime": "services.infra:TodoRuntime", "host": "api", "name": "acme-api-{stage}", "runs_as": "services.infra:ApiAccount",
                    "grants": [{"who": "allUsers", "may": "roles/run.invoker", "within": ""}], "reaches": ["services.infra:Uploads"]}
    [uploads] = [r for r in said["resources"] if r["resource"] == "services.infra:Uploads"]
    assert uploads["kind"] == "bucket" and uploads["name"] == "acme-uploads-{stage}" and uploads["sends"] == [] and uploads["to"] == ""
    assert uploads["grants"] == [{"who": "services.infra:ApiAccount", "may": "roles/storage.objectAdmin", "within": ""},
                                 {"who": "services.infra:ReportReader", "may": "roles/storage.objectViewer", "within": "reports/"}]
    [nightly] = [r for r in said["resources"] if r["resource"] == "services.infra:Nightly"]
    assert nightly["sends"] == [{"method": "GET", "path": "/todos"}] and nightly["to"] == "api"
    [link] = [link for link in said["links"] if link["asker"] == "services.infra:Nightly"]
    assert link["answers"] == ["services.api:ReadTodo", "services.api:FindTodos"] and link["host"] == "api"
