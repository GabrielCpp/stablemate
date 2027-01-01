from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

from ostler import words
from ostler.layered.play.calling import Came
from ostler.layered.play.memory import Memory
from ostler.layered.play.session import Session
from ostler.layered.play.signin import Signer


class AccountRole(words.Record):
    account = words.Field(str)
    role = words.Field("member", "admin")


class Credential(words.Record):
    email = words.Field(str, unique=True)
    password = words.Field(str)
    roles = words.Field([AccountRole])
    token = words.Field(str)


class HostedAuth(words.Place):
    at = words.At(words.store, product="Hosted Auth", shared_with="the web app")
    email = words.Keeps(Credential.email, unique=True)
    password = words.Keeps(Credential.password)
    roles = words.Keeps(Credential.roles)
    token = words.Keeps(Credential.token)


class AddUser(words.Move):
    to = HostedAuth
    does = "add"
    takes = {"email": Credential.email, "password": Credential.password, "roles": Credential.roles}
    answers = {"done": "ok", "taken": "refused", None: "refused"}


class ChangeRoles(words.Move):
    to = HostedAuth
    does = "change"
    rows = HostedAuth.email
    changes = HostedAuth.roles
    takes = {"email": Credential.email, "roles": Credential.roles}
    answers = {"done": "ok", "nothing": "refused", None: "refused"}


class VerifyToken(words.Move):
    to = HostedAuth
    does = "read"
    rows = HostedAuth.token
    takes = {"token": Credential.token}
    gives = HostedAuth
    answers = {"found": "ok", "nothing": "refused", None: "refused"}


class UserAdded(words.Result):
    email = Credential.email


class UserExists(words.Result):
    pass


class RolesChanged(words.Result):
    email = Credential.email


class NoUser(words.Result):
    pass


class SignedIn(words.Result):
    email = Credential.email
    roles = Credential.roles


class NotSignedIn(words.Result):
    pass


class IsAdmin(words.Result):
    pass


class NotAdmin(words.Result):
    pass


class SecretRead(words.Result):
    email = Credential.email


class CreateUser(words.Core):
    results = (UserAdded, UserExists)

    def run(self, email: Any, password: Any, role: Any):
        reply = yield AddUser(email=email, password=password, roles=[{"account": "acc1", "role": role}])
        if reply.refused:
            return UserExists()
        return UserAdded(email=email)


class UpdateRoles(words.Core):
    results = (RolesChanged, NoUser)

    def run(self, email: Any, role: Any):
        reply = yield ChangeRoles(email=email, roles=[{"account": "acc1", "role": role}])
        if reply.refused:
            return NoUser()
        return RolesChanged(email=email)


class CheckSignedIn(words.Core):
    results = (SignedIn, NotSignedIn)

    def run(self, token: Any):
        reply = yield VerifyToken(token=token)
        if reply.refused:
            return NotSignedIn()
        return SignedIn(email=reply.email, roles=reply.roles)


class CheckAdmin(words.Core):
    results = (IsAdmin, NotAdmin)

    def run(self, roles: Any):
        if any(item.get("role") == "admin" for item in roles):
            return IsAdmin()
        return NotAdmin()


class ReadSecret(words.Core):
    results = (SecretRead,)

    def run(self, email: Any):
        return SecretRead(email=email)


class AuthAround(words.Around):
    on = words.call
    entries = "/admin"
    open_to = (SignedIn, IsAdmin)
    takes = {"token": words.From("header", name="Authorization", of=Credential.token, wrong=NotSignedIn)}
    answers = {
        NotSignedIn: words.Shows(words.call, status=401, body={"error": "unauthenticated"}),
        NotAdmin: words.Shows(words.call, status=403, body={"error": "forbidden"}),
    }
    again = "last"
    other_method = "anything else"
    origins = ()


class CreateUserCmd(words.Entry):
    on = words.command
    address = "auth create EMAIL PASSWORD ROLE"
    takes = {
        "email": words.From("argument", name="EMAIL", of=Credential.email, wrong=UserExists),
        "password": words.From("argument", name="PASSWORD", of=Credential.password, wrong=UserExists),
        "role": words.From("argument", name="ROLE", of=AccountRole.role, wrong=UserExists),
    }
    runs = CreateUser
    answers = {
        UserAdded: words.Shows(words.command, exit=0),
        UserExists: words.Shows(words.command, exit=1),
    }


class SetRoleCmd(words.Entry):
    on = words.command
    address = "auth role EMAIL ROLE"
    takes = {
        "email": words.From("argument", name="EMAIL", of=Credential.email, wrong=NoUser),
        "role": words.From("argument", name="ROLE", of=AccountRole.role, wrong=NoUser),
    }
    runs = UpdateRoles
    answers = {
        RolesChanged: words.Shows(words.command, exit=0),
        NoUser: words.Shows(words.command, exit=1),
    }


class AdminOne(words.Entry):
    on = words.call
    address = "GET /admin/one"
    runs = ReadSecret
    answers = {SecretRead: words.Shows(words.call, status=200, body={"email": SecretRead.email})}


class AdminTwo(words.Entry):
    on = words.call
    address = "GET /admin/two"
    runs = ReadSecret
    answers = {SecretRead: words.Shows(words.call, status=200, body={"email": SecretRead.email})}


class FallbackCall(words.Entry):
    on = words.call
    address = "anything else"
    gives = words.Shows(words.call, status=404)


class FallbackCmd(words.Entry):
    on = words.command
    address = "anything else"
    gives = words.Shows(words.command, exit=2)


class AuthService(words.Service):
    """Serves secrets to admins."""

    entries = (CreateUserCmd, SetRoleCmd, AdminOne, AdminTwo, FallbackCall, FallbackCmd)
    without = {"logs": "in-memory test app writes no log"}


class RoleGatedApp:
    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self.tokens: dict[str, str] = {}
        self.sign_in_calls = 0

    def sign_in(self, text: str) -> Came:
        self.sign_in_calls += 1
        lines = []
        for raw in text.splitlines():
            row = json.loads(raw)
            email = row["email"]
            user = self.users[email]
            role = user["roles"][0]["role"]
            token = f"tok-{email}-{role}-{self.sign_in_calls}"
            self.tokens[token] = email
            lines.append(json.dumps({"token": token, "roles": user["roles"]}))
        return Came(0, "\n".join(lines) + "\n")

    def call(self, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> Came:
        if method != "GET" or path not in ("/admin/one", "/admin/two"):
            return Came(404)
        token = headers.get("Authorization", "")
        email = self.tokens.get(token)
        if email is None:
            return Came(401, json.dumps({"error": "unauthenticated"}))
        if not any(item["role"] == "admin" for item in self.users[email]["roles"]):
            return Came(403, json.dumps({"error": "forbidden"}))
        return Came(200, json.dumps({"email": email}))

    def command(self, args: list[str], text: str = "", settings: Mapping[str, str] | None = None) -> Came:
        if len(args) == 5 and args[:2] == ["auth", "create"]:
            email, password, role = args[2], args[3], args[4]
            if role not in ("member", "admin") or email in self.users:
                return Came(1)
            self.users[email] = {"email": email, "password": password, "roles": [{"account": "acc1", "role": role}]}
            return Came(0)
        if len(args) == 4 and args[:2] == ["auth", "role"]:
            email, role = args[2], args[3]
            if role not in ("member", "admin") or email not in self.users:
                return Came(1)
            self.users[email]["roles"] = [{"account": "acc1", "role": role}]
            return Came(0)
        return Came(2)

    def printed(self) -> tuple[str, str] | None:
        return None

    def cut(self) -> bool:
        return False

    def restore(self) -> None:
        pass


def _ns() -> dict[str, Any]:
    return {
        "AccountRole": AccountRole,
        "Credential": Credential,
        "HostedAuth": HostedAuth,
        "AddUser": AddUser,
        "ChangeRoles": ChangeRoles,
        "VerifyToken": VerifyToken,
        "UserAdded": UserAdded,
        "UserExists": UserExists,
        "RolesChanged": RolesChanged,
        "NoUser": NoUser,
        "SignedIn": SignedIn,
        "NotSignedIn": NotSignedIn,
        "IsAdmin": IsAdmin,
        "NotAdmin": NotAdmin,
        "SecretRead": SecretRead,
        "CreateUser": CreateUser,
        "UpdateRoles": UpdateRoles,
        "CheckSignedIn": CheckSignedIn,
        "CheckAdmin": CheckAdmin,
        "ReadSecret": ReadSecret,
        "AuthAround": AuthAround,
        "CreateUserCmd": CreateUserCmd,
        "SetRoleCmd": SetRoleCmd,
        "AdminOne": AdminOne,
        "AdminTwo": AdminTwo,
        "FallbackCall": FallbackCall,
        "FallbackCmd": FallbackCmd,
        "AuthService": AuthService,
    }


def test_signs_in_picks_passing_person_and_exercises_gate_refusal(tmp_path: Path) -> None:
    app = RoleGatedApp()
    ns = _ns()
    session = Session(ns, tmp_path, cast(Any, app), signing_in=app.sign_in)
    session.memory.tables[HostedAuth] = [
        {"email": "admin@example.com", "password": "pw1", "roles": [{"account": "acc1", "role": "admin"}], "token": None},
        {"email": "member@example.com", "password": "pw2", "roles": [{"account": "acc1", "role": "member"}], "token": None},
    ]
    app.users["admin@example.com"] = {"email": "admin@example.com", "password": "pw1", "roles": [{"account": "acc1", "role": "admin"}]}
    app.users["member@example.com"] = {"email": "member@example.com", "password": "pw2", "roles": [{"account": "acc1", "role": "member"}]}

    played = session.play(only={"AdminOne", "AdminTwo"})

    assert played.findings == []
    assert played.unsaid == {}
    assert ("AdminOne", "SecretRead") in played.reached
    assert ("AdminTwo", "SecretRead") in played.reached
    assert any(end == "NotAdmin" for _, end in played.reached)
    assert any(end == "NotSignedIn" for _, end in played.reached)
    assert app.sign_in_calls == 3


def test_signer_invalidates_on_row_change_and_expires_after_ttl(tmp_path: Path) -> None:
    now = [100.0]
    calls: list[list[dict[str, Any]]] = []

    def program(text: str) -> Came:
        batch = [json.loads(line) for line in text.splitlines()]
        calls.append(batch)
        out = [json.dumps({"token": f"tok-{len(calls)}-{row['email']}"}) for row in batch]
        return Came(0, "\n".join(out) + "\n")

    signer = Signer(program, ttl=1800.0, clock=lambda: now[0])
    memory = Memory(tmp_path, signer=signer)
    memory.play(AddUser(email="a@example.com", password="pw", roles=[{"account": "acc1", "role": "member"}]))

    assert memory.known(Credential.token) == ["tok-1-a@example.com"]
    assert len(calls) == 1

    kept = memory.snapshot()
    memory.restore(kept)
    assert memory.known(Credential.token) == ["tok-1-a@example.com"]
    assert len(calls) == 1

    memory.play(ChangeRoles(email="a@example.com", roles=[{"account": "acc1", "role": "admin"}]))
    assert memory.known(Credential.token) == ["tok-2-a@example.com"]
    assert len(calls) == 2

    now[0] += 1801.0
    assert memory.known(Credential.token) == ["tok-3-a@example.com"]
    assert len(calls) == 3


@pytest.mark.parametrize(("came", "fragment"), [
    (Came(1, "", "wrong password"), "wrong password"),
    (Came(0, ""), "gave 0 lines"),
])
def test_signer_failure_reports_unsaid(tmp_path: Path, came: Came, fragment: str) -> None:
    memory = Memory(tmp_path, signer=Signer(lambda _: came))
    memory.play(AddUser(email="a@example.com", password="pw", roles=[]))

    with pytest.raises(Exception, match=fragment):
        memory.known(Credential.token)
