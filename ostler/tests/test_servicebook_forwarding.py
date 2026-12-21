"""A page that calls through a gateway is read against the book of the service that answers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook import Screen
from ostler.servicebook.forwarding import arrived
from ostler.servicebook.pages import Pages
from ostler.servicebook.stack import Stack, read_stack
from ostler.servicebook.values import View
from ostler.stack_v1 import check_file

STACK = """
services:
  api:
    about: answers the calls
    address: api
  auth:
    about: signs people in
    address: auth
  gateway:
    about: the address a browser opens
    address: gateway
    forwards:
      /api: api
      /api/sign: auth/sign
"""


@pytest.fixture
def stack(tmp_path: Path) -> Stack:
    file = tmp_path / "stack.yml"
    file.write_text(STACK, encoding="utf-8")
    made = read_stack(file, {}, tmp_path)
    made.state = {"ports": {"api": 1, "auth": 2, "gateway": 3}}
    return made


@pytest.mark.parametrize(("asked", "reached"), [
    ("http://gateway.localhost:3/api/items/7?full=1", ("http://api.localhost:1", "/items/7")),
    ("http://gateway.localhost:3/api/sign/in", ("http://auth.localhost:2", "/sign/in")),
    ("http://gateway.localhost:3/apiary", ("http://gateway.localhost:3", "/apiary")),
    ("http://api.localhost:1/api/items", ("http://api.localhost:1", "/api/items")),
    ("http://elsewhere.test/api/items", ("http://elsewhere.test", "/api/items")),
])
def test_a_call_arrives_where_the_longest_forwarded_path_sends_it(stack: Stack, asked: str, reached: tuple[str, str]) -> None:
    assert arrived(stack, asked) == reached


class ListItems:
    route = "GET /items"


class Items(Screen):
    """Lists the items."""

    path = "/items"


class Reads(Pages):
    """Pages of a book whose one screen reads the items."""

    def __init__(self, stack: Stack) -> None:
        home = SimpleNamespace(vendor=False, entry=lambda _: SimpleNamespace(address="api"))
        judge = SimpleNamespace(hold=lambda *_, **__: View(None, ""))
        player: Any = SimpleNamespace(stack=stack, judge=judge, asked=lambda *_: None,
                                      library=SimpleNamespace(home=lambda _: home))
        super().__init__(player)

    def _reads(self, of: Any) -> list[Any]:
        return [ListItems]


def test_a_screen_finds_the_answer_its_page_got_through_the_gateway(stack: Stack) -> None:
    answer = SimpleNamespace(url="http://gateway.localhost:3/api/items", status=200, text=lambda: '{"count": 2}',
                             request=SimpleNamespace(method="GET"))
    window: Any = SimpleNamespace(answers=[answer])

    account: Any = SimpleNamespace()
    _, raw = Reads(stack)._answer(window, Items, account)

    assert raw == {"count": 2}


def test_a_path_forwarded_to_no_address_of_the_stack_is_refused(tmp_path: Path) -> None:
    file = tmp_path / "services" / "acme" / "stack" / "stack.yml"
    (file.parent / "services").mkdir(parents=True)
    file.write_text(STACK.replace("auth/sign", "login/sign"), encoding="utf-8")
    for name in ("api", "auth", "gateway"):
        (file.parent / "services" / f"{name}.yml.j2").write_text("image: alpine:3.20\n", encoding="utf-8")

    _, errors, _ = check_file(tmp_path, file)

    assert errors == ["services/acme/stack/stack.yml: service `gateway` forwards `/api/sign` to unknown address `login/sign`"]
