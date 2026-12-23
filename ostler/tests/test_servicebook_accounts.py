"""The account behind a role: the one `accounts` of stack.yml names, or one the play makes."""

from __future__ import annotations

import json
import time
from base64 import urlsafe_b64encode
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from servicebook_desk import BOOK, MODULE, STACK, alone, lay

from ostler.servicebook.checking import check
from ostler.servicebook.commands import stack_of
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import read_stack
from ostler.servicebook.values import View
from ostler.servicebook.wire import Said
from ostler.servicebook.words import Actor, Interaction, Screen

SIGN_IN = """
from ostler.book import Actor, Answer, Endpoint, Field, Opaque, secret


class SignIn(Endpoint):
    \"\"\"Gives a person a proof of who they are.\"\"\"
    route = "POST /sign-in"
    takes = {"email": Field(str), "password": Field(str)}
    answers = (Answer(200, {"proof": Opaque()}),)
    source = "app/notes.py::add"


reader = Actor("site reader", signs_in=SignIn, told={"password": secret("reader")})
named = Actor("site reader", signs_in=SignIn, told={"password": secret("reader"), "name": "Ada Reader"})
newcomer = Actor("newcomer", signs_in=SignIn, told={"password": secret("reader")}, fresh=True)
"""

VENDOR = """
from ostler.servicebook import Actor, Answer, Endpoint, Field, Opaque, secret


class Proof(Answer, code=200):
    lasts: str = Field(str)
    proof: str = Opaque(why="the vendor signs it")


class SignIn(Endpoint):
    \"\"\"Gives a person a proof of who they are.\"\"\"
    route = "POST /sign-in"
    takes = {"email": Field(str), "password": Field(str)}
    source = "https://vendor.example.com/docs"

    def result(self) -> Proof:
        return Proof()


reader = Actor("site reader", signs_in=SignIn, told={"password": secret("reader")})
"""


def made(root: Path, accounts: str, role: str, *proofs: str) -> tuple[Player, Any, dict[str, Any]]:
    lay(root, {**BOOK, "sign_in.py": SIGN_IN})
    file = root / "services" / "desk" / "stack" / "stack.yml"
    file.write_text(accounts + STACK, encoding="utf-8")
    sent: dict[str, Any] = {}
    given = iter(proofs)

    class Asking(Player):
        def ask(self, of: Any, actor: Any = None, sends: Any = None, **_: Any) -> View:
            sent.update(sends or {})
            return View(200, "", {"proof": next(given, "signed")})

    with alone():
        library = Library(root)
        library.book(MODULE)
        stack = read_stack(file, {}, root / "copies")
        stack.state["secrets"] = {"reader": "generated"}
        actor = getattr(import_module(f"{MODULE}.sign_in"), role)
        player = Asking(library, stack, Report(MODULE, "local", lambda _: None))
        player.account(actor)
        return player, actor, sent


def opened(root: Path, accounts: str, role: str) -> tuple[Any, dict[str, Any]]:
    player, actor, sent = made(root, accounts, role)
    return player.account(actor), sent


def test_a_role_signs_in_with_the_account_its_stack_names(tmp_path: Path) -> None:
    account, sent = opened(tmp_path, "accounts:\n  site reader: reader@example.com\n", "reader")

    assert sent == {"email": "reader@example.com", "password": "generated"}
    assert account.proof == "signed"


def test_a_role_the_stack_does_not_name_sends_only_what_it_is_told(tmp_path: Path) -> None:
    _, sent = opened(tmp_path, "accounts:\n  somebody else: other@example.com\n", "reader")

    assert sent == {"password": "generated"}


def test_what_a_sign_in_does_not_take_stays_with_the_person(tmp_path: Path) -> None:
    account, sent = opened(tmp_path, "accounts:\n  site reader: reader@example.com\n", "named")

    assert sent == {"email": "reader@example.com", "password": "generated"}
    assert account.known()["name"] == "Ada Reader"


@pytest.mark.parametrize(("accounts", "role", "why"), [
    ("accounts:\n  newcomer: reader@example.com\n", "newcomer", "is fresh"),
    ("accounts:\n  site reader: {saddlebag: acme-reader}\n", "reader", "write the email"),
])
def test_an_account_the_play_cannot_use_is_refused(tmp_path: Path, accounts: str, role: str, why: str) -> None:
    with pytest.raises(BookError, match=why):
        opened(tmp_path, accounts, role)


@pytest.mark.parametrize(("generates", "refused"), [("generates: [reader]\n", False), ("generates: [writer]\n", True), ("", True)])
def test_a_page_that_names_a_secret_the_stack_does_not_make_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], generates: str, refused: bool,
) -> None:
    lay(tmp_path, {**BOOK, "sign_in.py": SIGN_IN})
    file = tmp_path / "services" / "desk" / "stack" / "stack.yml"
    file.write_text(generates + STACK, encoding="utf-8")

    with alone():
        library = Library(tmp_path)
        check(library, library.book(MODULE), stack_of, None)

    assert ("sign_in.py:13 names the secret reader, which `generates` of stack.yml does not make" in capsys.readouterr().out) is refused


def test_a_vendor_that_says_its_sign_in_with_result_gives_a_proof(tmp_path: Path) -> None:
    service = BOOK["service.py"].replace('app="app",', 'documentation=("https://vendor.example.com/docs",), format=1,')
    lay(tmp_path, {**BOOK, "service.py": service, "sign_in.py": VENDOR})
    file = tmp_path / "services" / "desk" / "stack" / "stack.yml"
    file.write_text("accounts:\n  site reader: reader@example.com\n" + STACK, encoding="utf-8")
    reply = {"lasts": "3600", "proof": "signed", "kind": "a field the vendor's book leaves out"}

    class Answering(Player):
        def send(self, of: Any, account: Any, sent: Any) -> Said:
            return Said(200, json.dumps(reply), reply)

    with alone():
        library = Library(tmp_path)
        library.book(MODULE)
        stack = read_stack(file, {}, tmp_path / "copies")
        stack.state["secrets"] = {"reader": "generated"}
        actor = import_module(f"{MODULE}.sign_in").reader
        account = Answering(library, stack, Report(MODULE, "local", lambda _: None)).account(actor)

    assert account.proof == "signed"


def test_a_person_types_what_they_sign_in_with_unless_the_step_says_otherwise() -> None:
    typed: list[dict[str, Any]] = []
    person = Account(Actor("site reader"), "signed", told={"email": "reader@example.com", "password": "generated"})

    class Typing(Pages):
        def window(self, account: Any) -> Any:
            return SimpleNamespace(answers=[])

        def touch(self, window: Any, of: Any, sends: Any) -> None:
            typed.append(dict(sends))

        def read(self, window: Any, of: Any, actor: Any) -> View:
            return View(None, "")

    class LogIn(Interaction):
        on = Screen

    pages = Typing(cast("Player", SimpleNamespace(account=lambda _: person, value=lambda given, _: given)))
    pages.perform(LogIn, person.actor, {})
    pages.perform(LogIn, person.actor, {"password": "wrong"})

    assert typed == [
        {"email": "reader@example.com", "password": "generated"},
        {"email": "reader@example.com", "password": "wrong"},
    ]


def token(ends: float) -> str:
    return ".".join(urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip("=") for part in ({"alg": "none"}, {"exp": ends}, {}))


@pytest.mark.parametrize(("left", "signs_in_again"), [(120, True), (3600, False)])
def test_a_role_whose_token_nearly_ends_signs_in_again_before_the_next_journey(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, left: int, signs_in_again: bool
) -> None:
    held = token(time.time() + left)

    player, reader, _ = made(tmp_path, "accounts:\n  site reader: reader@example.com\n", "reader", held)
    monkeypatch.setattr(player.stack, "calls", lambda since=0: [])
    player.entries.begin(empty=False)

    assert (player.account(reader).proof != held) == signs_in_again
    assert player.account(reader).told == {"email": "reader@example.com", "password": "generated"}
