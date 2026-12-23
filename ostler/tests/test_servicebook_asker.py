"""Who asks decides the value of a condition its book binds to people."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import Any, cast

import pytest

from servicebook_desk import BOOK, MODULE, alone, lay

from ostler.servicebook import Actor, Answer, Endpoint, OneOf
from ostler.servicebook.case_play import play_layered_operations
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.report import Report
from ostler.servicebook.stack import read_stack
from ostler.servicebook.values import Asked, Mismatch
from ostler.servicebook.wire import Said

ROLES = """
from typing import Literal

from ostler.servicebook import Actor, Answer, Condition, Endpoint, Field, OneOf, Opaque, secret


class Proof(Answer, code=200):
    proof: str = Opaque(why="the service signs it")


class SignIn(Endpoint):
    \"\"\"Gives a person a proof of who they are.\"\"\"
    route = "POST /sign-in"
    takes = {"email": Field(str)}
    source = "app/notes.py::add"

    def result(self) -> Proof:
        return Proof()


class SignInByLink(Endpoint):
    \"\"\"Gives a person who followed a link a proof of who they are.\"\"\"
    route = "POST /sign-in-by-link"
    takes = {"email": Field(str)}
    source = "app/notes.py::add"

    def result(self) -> Proof:
        return Proof()


keeper = Actor("keeper", signs_in=SignIn)
invited = Actor("invited", signs_in=SignInByLink)
reader = Actor("reader", signs_in=SignIn)
guest = Actor("guest", signs_in=SignIn)
newcomer = Actor("newcomer")
forger = Actor("forger", signs_in=secret())


class Listed(Answer, code=200):
    pass


class Unauthorized(Answer, code=401):
    pass


class Forbidden(Answer, code=403):
    pass


class Refused(Answer, code=400):
    pass


class ListKeys(Endpoint):
    \"\"\"Lists the keys for whoever keeps them.\"\"\"
    route = "GET /keys"
    by = ADMITTED
    token: Literal["a token", "missing"] = OneOf("a token", "missing", alone="the caller sends it", code="app/notes.py::add")
    headers = {"Authorization": token}
    trust: Literal["signed", "forged"] = Condition({"signed": TRUSTED, "forged": forger}, code="app/notes.py::add")
    keeps: Literal["keeps keys", "keeps none"] = Condition({"keeps keys": keeper, "keeps none": BARRED}, code="app/notes.py::add")
    goes_to: Literal["somebody else", "whoever asks"] = Condition(
        {"somebody else": reader, "whoever asks": keeper}, code="app/notes.py::add")
    source = "app/notes.py::add"

    def result(self) -> Listed | Unauthorized | Forbidden | Refused:
        if self.token == "missing" or self.trust == "forged":
            return Unauthorized()
        if self.keeps == "keeps none":
            return Forbidden()
        if self.goes_to == "whoever asks":
            return Refused()
        return Listed()
"""


def laid(root: Path, trusted: str = "keeper", admitted: str = "keeper", barred: str = "reader") -> tuple[Library, Any]:
    service = BOOK["service.py"].replace('app="app",', 'app="app", format=1,')
    roles = ROLES.replace("TRUSTED", trusted).replace("ADMITTED", admitted).replace("BARRED", barred)
    lay(root, {**BOOK, "service.py": service, "roles.py": roles})
    library = Library(root)
    library.book(MODULE)
    return library, import_module(f"{MODULE}.roles")


@pytest.mark.parametrize("trusted", ["keeper", "reader"])
@pytest.mark.parametrize(("who", "code"), [("keeper", 200), ("reader", 403), ("guest", 403), ("newcomer", 403), ("invited", 403), ("forger", 401)])
def test_an_answer_is_held_to_the_case_of_the_person_who_asked(tmp_path: Path, trusted: str, who: str, code: int) -> None:
    with alone():
        library, roles = laid(tmp_path, trusted)
        outcomes = Outcomes(library)
        asked = Asked(Account(getattr(roles, who), "signed"), {})

        assert outcomes.hold(roles.ListKeys, asked, Said(code, "", None)).view.code == code
        for other in {200, 400, 401, 403} - {code}:
            with pytest.raises(Mismatch):
                outcomes.hold(roles.ListKeys, asked, Said(other, "", None))


@pytest.mark.parametrize(("who", "code"), [("keeper", 200), ("guest", 200), ("invited", 403)])
def test_whoever_signs_in_as_the_admitted_one_does_and_nobody_barred_does_is_let_in(tmp_path: Path, who: str, code: int) -> None:
    with alone():
        library, roles = laid(tmp_path, barred="invited")
        asked = Asked(Account(getattr(roles, who), "signed"), {})

        assert Outcomes(library).hold(roles.ListKeys, asked, Said(code, "", None)).view.code == code


@pytest.mark.parametrize(("beside", "fault"), [
    ({"www-authenticate": 'Bearer realm="desk"'}, None),
    ({"www-authenticate": "Basic"}, "answered www-authenticate: Basic"),
    ({}, "sent no www-authenticate"),
])
def test_an_answer_is_held_to_the_headers_the_book_states(tmp_path: Path, beside: dict[str, str], fault: str | None) -> None:
    class Asks(Endpoint):
        """Asks who is calling."""

        route = "GET /who"

        def result(self) -> Answer:
            return Answer(401, headers={"WWW-Authenticate": 'Bearer realm="<realm>"'})

    with alone():
        library, _ = laid(tmp_path)
        said = Said(401, "", None, beside=beside)
        asked = Asked(Account(Actor("guest", about="Somebody who never signed in."), None), {})
        if fault is None:
            assert Outcomes(library)._fits(Asks, Asks().result(), asked, said).code == 401
            return
        with pytest.raises(Mismatch, match=fault):
            Outcomes(library)._fits(Asks, Asks().result(), asked, said)


@pytest.mark.parametrize(("beside", "fault"), [
    ({}, None),
    ({"access-control-allow-origin": "https://other.example"}, "answered access-control-allow-origin: https://other.example"),
])
def test_an_answer_the_book_says_carries_no_header_is_held_to_that(tmp_path: Path, beside: dict[str, str], fault: str | None) -> None:
    class Asks(Endpoint):
        """Asks from another web origin."""

        route = "GET /who"

        def result(self) -> Answer:
            return Answer(200, headers={"Access-Control-Allow-Origin": None})

    with alone():
        library, _ = laid(tmp_path)
        said = Said(200, "", None, beside=beside)
        asked = Asked(Account(Actor("guest", about="Somebody who never signed in."), None), {})
        if fault is None:
            assert Outcomes(library)._fits(Asks, Asks().result(), asked, said).code == 200
            return
        with pytest.raises(Mismatch, match=fault):
            Outcomes(library)._fits(Asks, Asks().result(), asked, said)


def test_a_number_among_named_values_is_refused_with_the_way_to_write_it() -> None:
    with pytest.raises(ValueError, match=r"Carries\(<field>=20\)"):
        OneOf("10", cast(str, 20), alone="how many rows")


@pytest.mark.parametrize(("admitted", "wrong"), [("(keeper, guest)", []), ("keeper", ["as guest"])])
def test_a_play_finds_only_the_people_the_book_bars_by_mistake(tmp_path: Path, admitted: str, wrong: list[str]) -> None:
    codes = {"keeper": 200, "guest": 200, "reader": 403, "invited": 403, "forger": 401}

    class Answering(Player):
        settled = 0.0

        def _open_account(self, actor: Any) -> Account:
            return Account(actor, "signed") if actor.signs_in else Account(actor, None)

        def send(self, of: Any, account: Any, sent: Any) -> Said:
            return Said(codes[account.actor.role] if account else 401, "", None)

    with alone():
        library, _ = laid(tmp_path, admitted=admitted)
        report = Report(MODULE, "local", lambda _: None)
        player = Answering(library, read_stack(tmp_path / "services" / "desk" / "stack" / "stack.yml", {}, tmp_path / "copies"), report)
        play_layered_operations(Probes(player, Pages(player), library.book(MODULE), only=("ListKeys",)))

    assert [each.where.split(",")[0] for each in report.findings] == wrong


def test_a_proof_may_be_the_whole_text_of_the_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class SigningIn(Player):
        def send(self, of: Any, account: Any, sent: Any) -> Said:
            return Said(200, "aaa.bbb-c_c.ddd", None)

    monkeypatch.setitem(globals(), "ROLES", ROLES.replace("class Proof(Answer, code=200):", 'class Proof(Answer, code=200, shape="<proof>"):')
                        .replace('Actor("keeper", ', 'Actor("keeper", told={"email": "ann"}, '))
    with alone():
        library, roles = laid(tmp_path)
        player = SigningIn(library, read_stack(tmp_path / "services" / "desk" / "stack" / "stack.yml", {}, tmp_path / "copies"),
                           Report(MODULE, "local", lambda _: None))
        assert player.account(roles.keeper).proof == "aaa.bbb-c_c.ddd"
