"""The environment an owner's book is started in when a journey needs one of its records."""

from __future__ import annotations

import sys
import types
from datetime import date
from typing import Iterator

import pytest

from ostler.book import Service
from ostler.book.environment import Environment
from ostler.book.owners import Owners

from book_fakes import Plain, Quiet, no_stack

OWNER = "services.owner"


class Arranges:
    pass


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Environment]]:
    held = types.ModuleType(f"{OWNER}.service")
    own = Environment("local", {"api": "http://owner.invalid"}, backstage=Arranges)
    setattr(held, "service", Service[Plain](name="owner", new_model=Plain, surface=lambda environment: Quiet(), journeys=(),
                                            stack=no_stack, environments={"local": own}))
    monkeypatch.setitem(sys.modules, f"{OWNER}.service", held)
    seen: list[Environment] = []

    def surfaced(service: Service[Plain], environment: Environment) -> Quiet:
        seen.append(environment)
        return Quiet()

    caller = Environment("local", {"api": "http://127.0.0.1:9", "web": "http://127.0.0.1:10"})
    Owners.begin(caller, surfaced, lambda service, surface: service.new_model(date(2026, 12, 9)))
    yield seen
    Owners.close()


def test_an_owner_starts_on_the_callers_hosts_with_the_backstage_of_its_own_environment(started: list[Environment]):
    Owners.owner(OWNER)
    [environment] = started
    assert environment.hosts == {"api": "http://127.0.0.1:9", "web": "http://127.0.0.1:10"}
    assert environment.backstage is Arranges
