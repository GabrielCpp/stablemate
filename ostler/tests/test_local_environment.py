from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book.dependencies import AppFlags, LaunchDarkly, StandIn
from ostler.book.environment import Environment
from ostler.book.errors import BookError


def test_a_local_environment_that_names_no_flag_service_is_served_by_the_stand_in() -> None:
    assert isinstance(Environment("local", hosts={"api": "ostler:"}).flags, StandIn)


def test_a_local_environment_keeps_the_flag_service_it_names() -> None:
    assert isinstance(Environment("local", hosts={"api": "ostler:"}, flags=AppFlags()).flags, AppFlags)


def test_a_deployed_environment_that_names_no_flag_service_has_none() -> None:
    assert Environment("prod", hosts={"api": "https://api.example.com"}).flags is None
    named = Environment("prod", hosts={"api": "https://api.example.com"}, flags=LaunchDarkly("p", "e"))
    assert isinstance(named.flags, LaunchDarkly)


def test_a_deployed_environment_refuses_a_host_it_does_not_list() -> None:
    with pytest.raises(BookError, match="knows no host called 'flags'"):
        Environment("prod", hosts={"api": "https://api.example.com"}).address("flags")


def test_a_local_environment_reads_a_host_it_does_not_list_from_its_stack_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    from ostler.book import environment as module

    seen: list[str] = []

    class Copy:
        name = "c1"
        directory = __import__("pathlib").Path("/nowhere")
        project = "p"

    monkeypatch.setattr(module.runtime, "copy_for", lambda root, name, code: seen.append(name) or Copy())
    monkeypatch.setattr(module.runtime, "touch_used", lambda directory: None)
    monkeypatch.setattr(module.commands, "env_root", lambda start: start)
    monkeypatch.setattr(module.commands, "read_book", lambda copy: {"flags": "http://localhost:23456"})
    monkeypatch.setattr(module.commands, "lookup", lambda copy, book, host: type("O", (), {"ok": True, "message": book[host]})())
    environment = Environment("local", hosts={"api": "ostler:c1"})
    assert environment.address("flags") == "http://localhost:23456"
    assert seen == ["c1"]


def test_a_local_environment_puts_the_stand_in_in_front_of_every_http_service_it_names_nothing_for() -> None:
    from ostler.book.dependencies import HttpService

    assert isinstance(Environment("local", hosts={"api": "ostler:"}).binding(HttpService("sign-in")), StandIn)


def test_a_deployed_environment_reaches_an_http_service_it_names_nothing_for_directly() -> None:
    from ostler.book.dependencies import HttpService

    assert Environment("prod", hosts={"api": "https://api.example.com"}).binding(HttpService("sign-in")) is None


def test_a_third_party_http_service_the_parts_name_is_no_open_call_of_the_book_graph() -> None:
    from ostler.book.dependencies import HttpService, Request
    from ostler.book.graphresolve import resolve_http_call, resolve_unlinked_dependencies

    vendor = HttpService("sign-in", settings={"api": "AUTH0_DOMAIN"})
    service: Any = SimpleNamespace(dependencies=(vendor,))
    assert resolve_unlinked_dependencies("events", service, {}, {}) == []
    assert resolve_http_call("events", "ReadEvents", Request(vendor, "GET", "/keys"), {}, {}) == ([], [])
    linked = HttpService("orders", host="orders")
    assert resolve_unlinked_dependencies("events", cast(Any, SimpleNamespace(dependencies=(linked,))), {}, {})


def test_a_local_environment_naming_no_delivery_carries_the_book_stream_on_the_stack_emulator() -> None:
    from ostler.book.delivery import Bus
    from ostler.book.dependencies import EventStream
    from ostler.book.service import Service

    local = SimpleNamespace(delivery=None, local=True, address=lambda host: {"aws": "http://localhost:14566"}[host])
    book = cast(Any, SimpleNamespace(name="events", dependencies=(EventStream("company-bus", "com.example.orders"),)))
    bus = Service.delivery(book, cast(Any, local))
    assert isinstance(bus, Bus) and (bus.name, bus.endpoint) == ("company-bus", "http://localhost:14566")
    assert Service.delivery(book, cast(Any, SimpleNamespace(delivery=None, local=False))) is None


def test_a_local_run_refuses_event_streams_on_two_buses() -> None:
    from ostler.book.dependencies import EventStream
    from ostler.book.service import Service

    streams = (EventStream("company-bus", "com.example.orders"), EventStream("audit-bus", "com.example.audit"))
    book = cast(Any, SimpleNamespace(name="events", dependencies=streams))
    with pytest.raises(BookError, match="event streams on company-bus and audit-bus, and a local run taps one bus"):
        Service.delivery(book, cast(Any, SimpleNamespace(delivery=None, local=True, address=lambda host: "")))
