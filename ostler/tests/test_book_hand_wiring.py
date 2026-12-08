from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Iterator

import pytest

from ostler.book.depcheck import migration_faults

SERVICE = '''from typing import Any, cast

from ostler.book import Bus, Environment, Service
from ostler.book.dependencies import HttpService, StandIn, Vendor

SIGN_IN = HttpService("sign-in", {"api": "AUTH_URL"})
LOCAL = Environment(
    "local", {"api": "ostler:"},
    delivery=Bus("bus", endpoint="http://localhost:14566"),
    flags=StandIn(),
    services={SIGN_IN: StandIn()},
)
PROD = Environment("prod", {"api": "https://api.example.com"}, delivery=Bus("bus"), services={SIGN_IN: Vendor("https://x")})
service = Service(name="events", new_model=object, surface=lambda environment: cast(Any, None), journeys=(),
                  stack=lambda log_dir: cast(Any, None), environments={"local": LOCAL, "prod": PROD})
'''

STACK = '''services:
  flags:
    address: flags
    port: 8080
  api:
    address: api
    needs: [flags]
'''


@pytest.fixture
def hand_wired(tmp_path: Path) -> Iterator[Path]:
    book = tmp_path / "wired" / "services" / "events"
    book.mkdir(parents=True)
    (book.parent / "__init__.py").write_text("")
    (book / "__init__.py").write_text("")
    (book / "service.py").write_text(SERVICE)
    (book.parent / "ops").mkdir()
    (book.parent / "ops" / "stack.yml").write_text(STACK)
    cached = {n: sys.modules.pop(n) for n in list(sys.modules) if n.split(".")[0] == "services"}
    sys.path.insert(0, str(tmp_path / "wired"))
    yield book
    sys.path.remove(str(tmp_path / "wired"))
    for name in [n for n in sys.modules if n.split(".")[0] == "services"]:
        del sys.modules[name]
    sys.modules.update(cached)


def test_the_check_names_each_line_of_hand_wiring_ostler_now_does_for_a_local_stack(hand_wired: Path) -> None:
    service = importlib.import_module("services.events.service").service
    found = [(f.name, f.problem) for f in migration_faults(service, "services.events")]
    wiring = "which ostler now does for a local environment: delete it"
    assert found == [
        ("environment local", f"{hand_wired / 'service.py'}:9 writes `delivery=Bus('bus', endpoint='http://localhost:14566')`, {wiring}"),
        ("environment local", f"{hand_wired / 'service.py'}:10 writes `flags=StandIn()`, {wiring}"),
        ("environment local", f"{hand_wired / 'service.py'}:11 writes `services={{SIGN_IN: StandIn()}}`, {wiring}"),
        ("stack service flags", f"{hand_wired.parent / 'ops' / 'stack.yml'}:2 is a hand-written stand-in at `address: flags`, "
                                "which ostler now adds to the stack: delete the service and its name from every needs:"),
    ]
