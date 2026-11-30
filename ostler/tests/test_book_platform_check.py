"""What `check` says of the platform statements of a book: its runtimes, resources and routes, and the notes a platform adds to a page book."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from book_todo import edited
from ostler.book import Service
from ostler.book.check import Finding, check

INFRA = "services.infra"


def _service(module: str) -> Service[Any]:
    return importlib.import_module(f"{module}.service").service


def _found(root: Path, module: str = INFRA) -> list[Finding]:
    return check(_service(module), module, str(root))


def _of(found: list[Finding], name: str) -> list[Finding]:
    return [f for f in found if f.name == name]


def _append(root: Path, book: str, relative: str, text: str) -> None:
    with (root / "services" / book / relative).open("a") as handle:
        handle.write(text)


def test_the_platform_book_checks_clean(root: Path):
    assert _found(root) == []


def test_a_runtime_the_service_does_not_list_is_a_registration_finding(root: Path):
    _append(root, "infra", "elements.py", '\n\nclass Stray(Runtime):\n    """Listed nowhere."""\n\n    host = "api"\n    name = "acme-stray"\n    source = ("app.py",)\n')
    [found] = _of(_found(root), "runtime Stray")
    assert found.blocks and "service.runtimes" in found.problem


def test_a_resource_the_service_does_not_list_is_a_registration_finding(root: Path):
    _append(root, "infra", "elements.py", '\n\nclass Stray(Resource):\n    """Listed nowhere."""\n\n    kind = "bucket"\n    name = "acme-stray"\n    source = ("app.py",)\n')
    [found] = _of(_found(root), "resource Stray")
    assert found.blocks and "service.resources" in found.problem


@pytest.mark.parametrize(("name", "old", "new", "said"), [
    ("resource Uploads", 'kind = "bucket"', 'kind = ""', "no kind"),
    ("resource Uploads", 'name = "acme-uploads-{stage}"', 'name = ""', "no name"),
    ("runtime TodoRuntime", 'host = "api"', 'host = ""', "no host"),
    ("runtime TodoRuntime", 'name = "acme-api-{stage}"', 'name = ""', "no name"),
])
def test_an_element_that_states_no_kind_name_or_host_fails(root: Path, name: str, old: str, new: str, said: str):
    edited(root, "services/infra/elements.py", old, new)
    [found] = [f for f in _of(_found(root), name) if said in f.problem]
    assert found.blocks


def test_a_word_in_a_name_that_an_environment_does_not_state_fails_and_names_the_environment(root: Path):
    edited(root, "services/infra/elements.py", 'name = "acme-uploads-{stage}"', 'name = "acme-uploads-{region}"')
    [found] = _of(_found(root), "resource Uploads")
    assert found.blocks and "{region}" in found.problem and "local" in found.problem


def test_a_word_in_the_who_of_a_grant_that_an_environment_does_not_state_fails(root: Path):
    edited(root, "services/infra/elements.py", 'Grant("allUsers", "roles/run.invoker")', 'Grant("{team}-users", "roles/run.invoker")')
    [found] = _of(_found(root), "runtime TodoRuntime")
    assert found.blocks and "{team}" in found.problem


def test_two_elements_of_one_kind_with_one_name_pattern_fail(root: Path):
    edited(root, "services/infra/elements.py", 'kind = "schedule"\n    name = "acme-nightly-{stage}"', 'kind = "bucket"\n    name = "acme-uploads-{stage}"')
    found = [f for f in _found(root) if "share" in f.problem or "same name" in f.problem]
    assert [f.name for f in found] == ["resource Nightly"] and found[0].blocks and "Uploads" in found[0].problem


def test_a_name_pattern_another_book_of_the_product_holds_for_the_same_kind_fails(root: Path):
    edited(root, "services/infra/elements.py", 'name = "acme-api-{stage}"\n    runs_as', 'name = "acme-api"\n    runs_as')
    (root / "services" / "kit" / "elements.py").write_text(
        'from ostler.book import Runtime\n\n\nclass KitRuntime(Runtime):\n    """Where the kit runs."""\n\n    host = "kit"\n    name = "acme-api"\n    source = ("app.py",)\n')
    edited(root, "services/kit/service.py", "from .routers import ALL as ROUTERS", "from .elements import KitRuntime\nfrom .routers import ALL as ROUTERS")
    edited(root, "services/kit/service.py", "    routers=ROUTERS,", "    routers=ROUTERS,\n    runtimes=(KitRuntime,),")
    [found] = _of(_found(root), "runtime TodoRuntime")
    assert found.blocks and "KitRuntime" in found.problem and "services.kit" in found.problem


@pytest.mark.parametrize(("old", "new"), [
    ('Grant(ApiAccount, "roles/storage.objectAdmin")', 'Grant(Ghost, "roles/storage.objectAdmin")'),
    ("runs_as = ApiAccount", "runs_as = Ghost"),
    ("reaches = (Uploads,)", "reaches = (Ghost,)"),
])
def test_a_class_no_book_of_the_product_registers_as_a_resource_fails_wherever_it_is_named(root: Path, old: str, new: str):
    edited(root, "services/infra/elements.py", old, new)
    edited(root, "services/infra/elements.py", "class ApiAccount(Resource):",
          'class Ghost(Resource):\n    """Defined, never registered."""\n\n    kind = "account"\n    name = "acme-ghost"\n    source = ("app.py",)\n\n\nclass ApiAccount(Resource):')
    named = [f for f in _found(root) if "Ghost" in f.problem and "registers" in f.problem]
    assert len(named) == 1 and named[0].blocks


def test_a_resource_that_sends_a_request_and_names_no_host_fails(root: Path):
    edited(root, "services/infra/elements.py", '    to = "api"\n', "")
    [found] = [f for f in _of(_found(root), "resource Nightly") if "`to`" in f.problem]
    assert found.blocks


def test_a_request_of_a_resource_that_no_endpoint_of_its_host_answers_fails_as_a_screens_does(root: Path):
    edited(root, "services/infra/elements.py", 'request("GET", "/todos")', 'request("GET", "/nothing-here")')
    [found] = _of(_found(root), "resource Nightly")
    assert found.blocks
    assert found.problem == ("asks `GET /nothing-here`, which goes to `api`, and no endpoint at `api` answers "
                             "`GET /nothing-here`: declare the endpoint in that host's book or correct the request")


def test_a_request_of_a_resource_to_a_host_no_book_covers_is_left_alone(root: Path):
    edited(root, "services/infra/elements.py", 'to = "api"', 'to = "elsewhere"')
    assert [f for f in _found(root) if f.name == "resource Nightly" and f.blocks] == []


def test_a_route_that_an_earlier_route_takes_first_is_never_reached_and_fails(root: Path):
    edited(root, "services/infra/elements.py", 'Route("/digest/**", to="digest"))', 'Route("/digest/**", to="digest"), Route("/api/x", to="digest"))')
    [found] = _of(_found(root), "router Gateway")
    assert found.blocks and "/api/x" in found.problem and "/api/**" in found.problem


def test_an_unseen_runtime_the_service_does_not_register_fails(root: Path):
    _append(root, "infra", "elements.py", '\n\nclass Ghost(Runtime):\n    """Defined and left out."""\n\n    host = "api"\n    name = "acme-ghost"\n    source = ("app.py",)\n')
    edited(root, "services/infra/service.py", "from .elements import", "from .elements import Ghost\nfrom .elements import")
    edited(root, "services/infra/service.py", "    unseen=(", '    unseen=(Unseen(Ghost, Because.NOT_DEPLOYED, "never deployed"), ')
    named = [f for f in _found(root) if "Ghost" in f.name and "Unseen" in f.problem]
    assert len(named) == 1 and named[0].blocks


def test_a_source_pointer_of_a_runtime_that_does_not_resolve_fails_with_the_app(root: Path):
    edited(root, "services/infra/elements.py", 'host = "api"\n    name = "acme-api-{stage}"\n    runs_as = ApiAccount\n    grants = (Grant("allUsers", "roles/run.invoker"),)\n    reaches = (Uploads,)\n    source = ("app.py",)',
          'host = "api"\n    name = "acme-api-{stage}"\n    runs_as = ApiAccount\n    grants = (Grant("allUsers", "roles/run.invoker"),)\n    reaches = (Uploads,)\n    source = ("gone.py",)')
    [found] = _of(_found(root), "TodoRuntime")
    assert "gone.py does not exist" in found.problem


def test_a_route_to_a_host_only_a_runtime_names_gives_no_finding(root: Path):
    edited(root, "services/infra/elements.py", 'Route("/digest/**", to="digest")', 'Route("/digest/**", to="ghost")')
    edited(root, "services/infra/elements.py", 'host = "digest"', 'host = "ghost"')
    assert _of(_found(root), "router Gateway") == []


def test_a_route_to_a_host_nothing_names_still_fails(root: Path):
    edited(root, "services/infra/elements.py", 'Route("/digest/**", to="digest")', 'Route("/digest/**", to="ghost")')
    [found] = _of(_found(root), "router Gateway")
    assert found.blocks and "ghost" in found.problem


def test_a_runtime_whose_host_no_endpoint_or_page_has_is_a_note_and_not_a_finding(root: Path):
    edited(root, "services/infra/elements.py", 'host = "digest"', 'host = "ghost"')
    [found] = _of(_found(root), "runtime DigestRuntime")
    assert found.told and not found.blocks and "ghost" in found.problem


def test_the_asks_a_page_keeps_at_its_own_host_with_nothing_to_answer_them_are_one_note_per_book(root: Path):
    [found] = [f for f in _found(root, "services.web") if f.name == "book services.web" and "stay" in f.problem]
    assert found.told and not found.blocks
    assert found.problem == ("2 asks stay at the page's own host web, where no endpoint answers: state a Router at that host or calls on the surface")


def test_a_router_or_calls_at_the_page_host_takes_the_note_away(root: Path):
    edited(root, "services/web/surface.py", 'calls = {"/todos": "api", "/users": "api"}', 'calls = {"/todos": "api", "/users": "api", "/sign-in": "api", "/definition": "api"}')
    assert [f for f in _found(root, "services.web") if "stay" in f.problem] == []


def test_a_screen_that_states_no_request_gets_one_note_and_one_that_states_or_feeds_a_list_gets_none(root: Path):
    edited(root, "services/kit/screens/home.py", "    sends = (action(\"/\", \"add\"),)\n", "")
    notes = [f for f in _found(root, "services.kit") if "states no request" in f.problem]
    assert [f.name for f in notes] == ["screen Home"] and notes[0].told and not notes[0].blocks
    assert notes[0].problem == "states no request: state in sends each request the page sends, or decline the note when it sends none"
