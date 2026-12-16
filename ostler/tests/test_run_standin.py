from __future__ import annotations

import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import Any, Iterator, cast

import pytest

from ostler.book import Command, CommandSurface, Environment, Exit, Lines, Object, Seed
from ostler.book.dependencies import EventStream, Flag, HttpService
from ostler.book.errors import BookError
from ostler.book.runstandin import RunStandIn
from ostler.book.scope import Scope

API = HttpService("events-api", {"evctl": "EVCTL_API_URL"})
DETAIL = Flag("show-event-detail", ("on", "off"), {"evctl": "LD_BASE_URI", "api": "LD_BASE_URI"})
BUS = EventStream("company-bus", "com.example.orders", {"evctl": "AWS_ENDPOINT_URL"})


class List(Command):
    does = "List the newest events."
    program = "evctl"
    argv = ("list",)
    args = Object("ListArgs")
    answers = (Exit(0, Lines(), "one line per event"),)


class Local(Environment):
    def address(self, host: str) -> str:
        return "http://localhost:14566" if host == "aws" else super().address(host)


class Upstream(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"upstream saw {self.path}".encode())

    def log_message(self, format: str, *args: Any) -> None:
        return None


@pytest.fixture
def upstream() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def stopped() -> Iterator[None]:
    yield
    Scope.close()


def book(*dependencies: Any) -> Any:
    return cast(Any, SimpleNamespace(name="evctl", endpoints=(List,), dependencies=dependencies))


def test_a_command_book_run_points_each_setting_at_its_own_stand_in_or_the_emulator(upstream: str) -> None:
    environment = Local("local", {"api": "ostler:", "aws": "ostler:"})
    surface = CommandSurface(Seed(), {"EVCTL_API_URL": upstream})
    RunStandIn.point(book(API, DETAIL, BUS), environment, surface)
    url = RunStandIn.url
    assert environment.address("flags") == url
    assert surface.environment == {"EVCTL_API_URL": f"{url}/services/events-api/parts/evctl",
                                   "LD_BASE_URI": f"{url}/parts/evctl", "AWS_ENDPOINT_URL": "http://localhost:14566"}
    with urllib.request.urlopen(f"{url}/services/events-api/parts/evctl/api/events", timeout=5) as reply:
        assert reply.read() == b"upstream saw /api/events"
    Scope.close()
    assert RunStandIn.server is None


def test_a_second_surface_of_the_run_reuses_the_stand_in_and_the_address_it_forwards_to(upstream: str) -> None:
    environment = Local("local", {"api": "ostler:"})
    first = RunStandIn.point(book(API), environment, CommandSurface(Seed(), {"EVCTL_API_URL": upstream}))
    url = RunStandIn.url
    second = RunStandIn.point(book(API), environment, CommandSurface(Seed(), {"EVCTL_API_URL": upstream}))
    assert RunStandIn.url == url and first.environment == second.environment


def test_an_http_setting_the_surface_gives_no_address_is_refused() -> None:
    with pytest.raises(BookError, match="gives evctl no EVCTL_API_URL, so the stand-in has no address to forward"):
        RunStandIn.point(book(API), Local("local", {"api": "ostler:"}), CommandSurface(Seed(), {}))


def test_a_deployed_environment_runs_the_commands_as_written(upstream: str) -> None:
    surface = CommandSurface(Seed(), {"EVCTL_API_URL": upstream})
    RunStandIn.point(book(API), Local("prod", {"api": "https://events.example.com"}), surface)
    assert surface.environment == {"EVCTL_API_URL": upstream} and RunStandIn.server is None
def test_a_program_the_stack_runs_too_keeps_the_settings_its_surface_gives_it() -> None:
    surface = CommandSurface(Seed(), {})
    RunStandIn.point(book(API, DETAIL, BUS), Local("local", {"evctl": "ostler:", "aws": "ostler:"}), surface)
    assert surface.environment == {} and RunStandIn.server is None
