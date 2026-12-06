"""Which endpoint of which book answers a request a screen declares: routers, a page's `calls`, the check, `explain` and `book system`."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from book_todo import edited
from ostler.book import Route, Router, Service, request
from ostler.book.check import Finding, check
from ostler.book.eventmap import books
from ostler.book.links import Ask, Link, asks, links
from ostler.book.search import cmd_explain, items


def _service(module: str) -> Service[Any]:
    return importlib.import_module(f"{module}.service").service


def _links(module: str) -> list[Link]:
    return links(books(module, _service(module))[0])


def _findings(module: str) -> list[Finding]:
    return [f for f in check(_service(module), module) if f.name.startswith(("screen ", "router ", "book "))]


def _link_of(module: str, screen: str, method: str, path: str) -> Link:
    [found] = [link for link in _links(module) if link.ask.asker.__name__ == screen and (link.ask.method, link.ask.path) == (method, path)]
    return found


class Edge(Router):
    """Hands paths on."""

    host = "kit"
    routes = (Route("/api/**", to="api", drops="/api"), Route("/api/x", to="other"), Route("/exact", to="api"))


def test_a_path_with_stars_matches_its_base_and_what_is_under_it_and_nothing_alike():
    route = Route("/api/**", to="api")
    assert [route.matches(p) for p in ("/api", "/api/x/y", "/apix", "/ap", "/")] == [True, True, False, False, False]


def test_a_path_without_stars_matches_only_itself():
    route = Route("/exact", to="api")
    assert [route.matches(p) for p in ("/exact", "/exact/x", "/exactly")] == [True, False, False]


def test_the_first_route_that_matches_wins():
    assert Edge.route_of("/api/x") == Edge.routes[0]
    assert Edge.route_of("/exact") == Edge.routes[2]
    assert Edge.route_of("/nothing") is None


def test_a_route_drops_its_prefix_on_a_segment_boundary():
    route = Route("/api/**", to="api", drops="/api")
    assert [route.dropped(p) for p in ("/api/users", "/api", "/apix/users")] == ["/users", "/", "/apix/users"]


def test_a_router_describes_its_docstring_then_one_line_per_route():
    assert Edge.describe().splitlines() == ["Hands paths on.", "/api/** -> api (drops /api)", "/api/x -> other", "/exact -> api"]


def test_a_request_names_its_verb_and_path():
    wanted = request("GET", "/todos", status="x")
    assert (getattr(wanted, "method"), getattr(wanted, "path")) == ("GET", "/todos")


def test_an_ask_through_a_router_reaches_the_endpoint_of_the_owner_with_the_prefix_dropped(root: Path):
    found = _link_of("services.kit", "Assign", "GET", "/api/users")
    assert found.host == "api"
    assert found.router is not None and found.router.__name__ == "Edge"
    assert found.route == found.router.routes[0]
    assert found.path == "/users"
    assert [(module, endpoint.__name__) for module, endpoint in found.answers] == [("services.api", "ListUsers")]


def test_an_ask_names_the_book_the_screen_the_verb_the_path_and_the_text_once(root: Path):
    [ask] = asks("services.kit", _service("services.kit"))
    assert isinstance(ask, Ask)
    assert (ask.module, ask.asker.__name__, ask.method, ask.path, ask.text) == ("services.kit", "Assign", "GET", "/api/users", "GET /api/users")


def test_an_ask_a_page_sends_to_another_address_resolves_through_its_calls(root: Path):
    found = _link_of("services.web", "ListPage", "GET", "/todos")
    assert found.host == "api" and found.router is None
    assert {endpoint.__name__ for _, endpoint in found.answers} == {"FindTodos", "ReadTodo"}
    assert {endpoint.__name__ for _, endpoint in _link_of("services.web", "EditForm", "PUT", "/todos").answers} == {"UpdateTodo"}


def test_the_longest_calls_prefix_on_a_segment_boundary_wins(root: Path):
    edited(root, "services/web/surface.py", 'calls = {"/todos": "api", "/users": "api"}', 'calls = {"/": "digest", "/todos": "api", "/todo": "digest", "/users": "api"}')
    assert _link_of("services.web", "ListPage", "GET", "/todos").host == "api"
    assert _link_of("services.web", "ListPage", "POST", "/sign-in").host == "digest"


def test_an_ask_no_router_or_calls_places_stays_at_the_page_host_and_is_open(root: Path):
    found = _link_of("services.web", "ListPage", "POST", "/sign-in")
    assert found.host == "web" and found.answers == ()


def test_check_fails_an_ask_no_endpoint_of_its_host_answers(root: Path):
    edited(root, "services/kit/screens/lists.py", 'request("GET", "/api/users")', 'request("GET", "/api/foo")')
    [found] = _findings("services.kit")
    assert found.blocks and found.name == "screen Assign"
    assert found.problem == ("asks `GET /api/foo`, which goes to `api` through Edge `/api/**`, and no endpoint at `api` answers `GET /foo`: "
                             "declare the endpoint in that host's book or correct the request")


def test_the_check_leaves_the_through_clause_out_when_no_router_was_used(root: Path):
    edited(root, "services/web/screens/users.py", 'request("GET", "/users")', 'request("POST", "/users")')
    found = [f for f in _findings("services.web") if f.blocks and f.name.startswith("screen ")]
    assert {f.name for f in found} == {"screen ListPage", "screen AddForm", "screen EditForm"}
    assert {f.problem for f in found} == {"asks `POST /users`, which goes to `api`, and no endpoint at `api` answers `POST /users`: "
                                          "declare the endpoint in that host's book or correct the request"}


def test_one_finding_says_how_many_asks_go_to_a_host_no_book_covers(root: Path):
    edited(root, "services/web/surface.py", '"/users": "api"', '"/users": "ghost", "/todos/x": "ghost"')
    [found] = [f for f in _findings("services.web") if "ghost" in f.problem]
    assert not found.told and found.name == "book services.web"
    assert "3 asks" in found.problem and "`ghost`" in found.problem and "calls" in found.problem and "Router" in found.problem


def test_an_ask_routed_to_a_page_host_with_no_endpoints_blocks_until_routed(root: Path):
    assert [(f.name, f.told) for f in _findings("services.web")] == [("book services.web", False)]
    assert _findings("services.kit") == []


def test_a_route_to_a_host_no_book_has_fails(root: Path):
    edited(root, "services/kit/routers.py", 'to="api"', 'to="nowhere"')
    found = [f for f in _findings("services.kit") if f.name == "router Edge"]
    assert len(found) == 1 and found[0].blocks
    assert "/api/**" in found[0].problem and "nowhere" in found[0].problem


def test_a_route_to_an_unknown_host_is_a_note_when_a_book_could_not_be_loaded(root: Path):
    edited(root, "services/kit/routers.py", 'to="api"', 'to="nowhere"')
    (root / "services" / "digest" / "service.py").write_text("raise RuntimeError('broken')\n")
    found = [f for f in _findings("services.kit") if f.name == "router Edge"]
    assert len(found) == 1 and found[0].told and "services.digest" in found[0].problem


def test_two_routers_on_one_host_fail(root: Path):
    with (root / "services" / "kit" / "routers.py").open("a") as handle:
        handle.write('\n\nclass Second(Router):\n    """Claims the same host."""\n\n    host = "kit"\n    routes = (Route("/other/**", to="api"),)\n\n\nALL = (Edge, Second)\n')
    found = [f for f in _findings("services.kit") if f.name == "router host kit"]
    assert len(found) == 1 and found[0].blocks
    assert "Edge" in found[0].problem and "Second" in found[0].problem


def test_a_router_the_service_does_not_list_is_a_registration_finding(root: Path):
    with (root / "services" / "kit" / "routers.py").open("a") as handle:
        handle.write('\n\nclass Stray(Router):\n    """Listed nowhere."""\n\n    host = "elsewhere"\n    routes = (Route("/s/**", to="api"),)\n')
    [found] = [f for f in check(_service("services.kit"), "services.kit") if f.name == "router Stray"]
    assert found.blocks and "service.routers" in found.problem


def test_a_routers_source_pointer_is_checked_with_the_app(root: Path):
    edited(root, "services/kit/routers.py", "kit/src/routes/api/users/+server.js", "kit/src/routes/gone.js")
    [found] = [f for f in check(_service("services.kit"), "services.kit", str(root)) if f.name == "Edge"]
    assert "kit/src/routes/gone.js does not exist" in found.problem


def test_a_decision_may_name_a_router(root: Path):
    (root / "services" / "kit" / "decisions").mkdir(exist_ok=True)
    (root / "services" / "kit" / "decisions" / "gateway.md").write_text("story: none\ndate: 2026-01-01\nelements: Edge\n\nThe gateway hands /api to the todo API.\n")
    assert [f for f in check(_service("services.kit"), "services.kit") if f.name == "decision gateway"] == []


def test_the_search_index_holds_a_router_with_its_routes_and_sources(root: Path):
    [row] = [item for item in items(_service("services.kit"), "services.kit") if item.kind == "router"]
    assert row.name == "Edge"
    assert "/api/** -> api (drops /api)" in row.lines
    assert "source: kit/src/routes/api/users/+server.js" in row.lines


def _explain(module: str, name: str, capsys: pytest.CaptureFixture[str]) -> str:
    cmd_explain(_service(module), SimpleNamespace(name=name, service=module))
    return capsys.readouterr().out


def test_explain_a_screen_prints_what_each_ask_goes_to(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("services.kit", "Assign", capsys)
    assert "asks:" in out
    assert "GET /api/users -> services.api:ListUsers through services.kit:Edge /api/**" in out


def test_explain_a_screen_names_an_ask_no_book_places(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("services.web", "ListPage", capsys)
    assert "POST /sign-in -> host web (no book)" in out
    line = next(line for line in out.splitlines() if "GET /todos ->" in line)
    assert "services.api:FindTodos" in line and "services.api:ReadTodo" in line


def test_explain_an_endpoint_prints_the_screens_that_ask_it(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("services.api", "ListUsers", capsys)
    assert "asked by:" in out
    assert "services.kit:Assign" in out and "services.web:ListPage" in out


def test_explain_a_router_prints_its_description_and_sources(root: Path, capsys: pytest.CaptureFixture[str]):
    out = _explain("services.kit", "Edge", capsys)
    assert "/api/** -> api (drops /api)" in out and "source: kit/src/routes/api/users/+server.js" in out


def test_explain_names_a_book_that_cannot_be_loaded_and_goes_on(root: Path, capsys: pytest.CaptureFixture[str]):
    (root / "services" / "digest" / "service.py").write_text("raise RuntimeError('broken')\n")
    out = _explain("services.kit", "Assign", capsys)
    assert "services.digest cannot be loaded" in out and "through services.kit:Edge" in out


def test_system_prints_every_router_then_every_link_then_every_open_ask(root: Path, capsys: pytest.CaptureFixture[str]):
    from ostler.book.cli import main

    assert main(["system", "services.kit"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == ["router services.kit:Edge at kit", "  /api/** -> api (drops /api)"]
    assert "link services.kit:Assign GET /api/users -> services.api:ListUsers through services.kit:Edge /api/**" in lines
    assert "open services.web:ListPage POST /sign-in -> host web" in lines
    assert lines.index("open services.web:ListPage POST /sign-in -> host web") > max(i for i, line in enumerate(lines) if line.startswith("link "))


def test_system_json_names_the_same_facts_as_fields(root: Path, capsys: pytest.CaptureFixture[str]):
    from ostler.book.cli import main

    assert main(["system", "services.kit", "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert set(said) == {"routers", "runtimes", "resources", "links", "open", "edges", "books", "disconnected"}
    assert [r for r in said["routers"] if r["router"].startswith("services.kit")] == [{"router": "services.kit:Edge", "host": "kit", "routes": [{"path": "/api/**", "to": "api", "drops": "/api"}]}]
    [assign] = [link for link in said["links"] if link["asker"] == "services.kit:Assign"]
    assert assign == {"asker": "services.kit:Assign", "method": "GET", "path": "/api/users", "host": "api", "resolved": "/users",
                      "answers": ["services.api:ListUsers"], "router": "services.kit:Edge", "route": "/api/**"}
    assert {"asker": "services.web:ListPage", "method": "POST", "path": "/sign-in", "host": "web"} in said["open"]


def test_the_fixtures_books_check_clean(root: Path):
    for module in ("services.api", "services.digest", "services.kit"):
        assert check(_service(module), module) == []
    assert [f.name for f in check(_service("services.web"), "services.web")] == ["book services.web"]
