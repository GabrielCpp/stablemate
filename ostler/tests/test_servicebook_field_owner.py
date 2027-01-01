"""A `Record` field (or `States`) keeps its original `owner` and `name` when reused on another class."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path
from typing import Any

from servicebook_desk import BOOK, MODULE, STACK, alone, lay

from ostler.servicebook.conditions import States
from ostler.servicebook.loading import Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import read_stack
from ostler.servicebook.states import Answer
from ostler.servicebook.values import View
from ostler.servicebook.wire import Said
from ostler.servicebook.words import Field, Opaque, Record


class _AuthAccount(Record):
    email = Field(str)
    password = Field(str)
    localId = Field(str)
    state = States("active", "deleted")
    unique = ("email",)


class _Photo(Record):
    id = Field(str)


class _SignedInTokens(Answer, code=200):
    idToken: Any = Opaque(why="JWT issued by auth service")
    email: Any = _AuthAccount.email
    localId: Any = _AuthAccount.localId
    photoId: Any = _Photo.id
    ownField: Any = Field(str)
    status = _AuthAccount.state


def test_reusing_record_field_on_answer_preserves_original_owner_and_name() -> None:
    assert (_AuthAccount.email.owner, _AuthAccount.email.name) == (_AuthAccount, "email")
    assert (_AuthAccount.localId.owner, _AuthAccount.localId.name) == (_AuthAccount, "localId")
    assert (_Photo.id.owner, _Photo.id.name) == (_Photo, "id")
    assert _AuthAccount.state is not None
    assert (_AuthAccount.state.owner, _AuthAccount.state.name) == (_AuthAccount, "state")
    assert (_SignedInTokens.ownField.owner, _SignedInTokens.ownField.name) == (_SignedInTokens, "ownField")


BOOK_WITH_REUSED_FIELDS = """
from ostler.servicebook import Actor, Answer, Endpoint, Field, Opaque, Record


class AuthAccount(Record):
    email = Field(str)
    password = Field(str)
    localId = Field(str)
    unique = ("email",)


class SignedInTokens(Answer, code=200):
    idToken: str = Opaque(why="JWT issued by auth service")
    email: str = AuthAccount.email
    localId: str = AuthAccount.localId


class SignIn(Endpoint):
    \"\"\"Signs a created member account in with its credentials.\"\"\"
    route = "POST /sign-in"
    takes = {"email": AuthAccount.email, "password": AuthAccount.password}
    source = "app/notes.py::add"

    def result(self) -> SignedInTokens:
        return SignedInTokens()


member = Actor("member", signs_in=SignIn)
"""


def test_player_proved_uses_record_fields_when_answer_reuses_them(tmp_path: Path) -> None:
    service = BOOK["service.py"].replace('app="app",', 'app="app", format=1,')
    lay(tmp_path, {**BOOK, "service.py": service, "auth.py": BOOK_WITH_REUSED_FIELDS})
    stack_file = tmp_path / "services" / "desk" / "stack" / "stack.yml"
    stack_file.write_text(STACK, encoding="utf-8")

    captured: list[dict[str, Any]] = []

    class CapturingPlayer(Player):
        def send(self, of: Any, account: Any, sent: Any) -> Said:
            captured.append(dict(sent))
            reply = {"idToken": "jwt-token-123", "email": sent["email"], "localId": "uid-42"}
            return Said(200, json.dumps(reply), reply)

    with alone():
        library = Library(tmp_path)
        library.book(MODULE)
        auth_mod = import_module(f"{MODULE}.auth")
        assert auth_mod.AuthAccount.email.owner is auth_mod.AuthAccount
        assert auth_mod.AuthAccount.localId.owner is auth_mod.AuthAccount

        stack = read_stack(stack_file, {}, tmp_path / "copies")
        player = CapturingPlayer(library, stack, Report(MODULE, "local", lambda _: None))
        record = auth_mod.AuthAccount(email="real-member@example.com", password="secret-password", localId="uid-42")
        account = player.proved(auth_mod.member, record, {})

        # outcomes._answered also matches reused Record fields with aliased Answer attribute names
        class Photo(Record):
            id = Field(str)

        class PhotoUploaded(Answer, code=201):
            photoId: Any = Photo.id

        extracted = player.judge.outcomes._answered(Photo, PhotoUploaded(), View(201, "", {"photoId": "p-99"}))
        assert extracted == {"id": "p-99"}

    assert captured == [{"email": "real-member@example.com", "password": "secret-password"}]
    assert account.proof == "jwt-token-123"
    assert account.person == "real-member@example.com"
