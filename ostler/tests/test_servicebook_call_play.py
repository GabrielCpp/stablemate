"""What a typed service asked of another is held to the calls its book states."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from servicebook_desk import lay_typed, probes_of

from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part, Stack

FILES = {
    "shared/__init__.py": "format = 1\n",
    "store/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('store', format=1, about='Keeps.', app='store', entries=(Entry('api', 'http', address='store'),))\n"
    ),
    "store/keep.py": (
        "from ostler.servicebook import Answer, Endpoint\n\n"
        "class Kept(Answer, code=200):\n    pass\n\n"
        "class ReadKept(Endpoint):\n    route = 'GET /kept/{id}'\n\n    def result(self) -> Kept:\n        return Kept()\n\n"
        "class Tally(Endpoint):\n    route = 'POST /tally'\n\n    def result(self) -> Kept:\n        return Kept()\n"
    ),
    "desk/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('desk', format=1, about='Asks.', app='desk', entries=(Entry('api', 'http', address='desk'),))\n"
    ),
    "desk/look.py": (
        "from __future__ import annotations\n"
        "from ostler.servicebook import Action, Answer, Call, Endpoint, From, Gives, Unreachable\n"
        "from services.callwork.store.keep import Kept, ReadKept, Tally\n\n"
        "class Found(Gives):\n    pass\n\n"
        "class Lost(Gives):\n    pass\n\n"
        "class Look(Action):\n"
        "    kept: str = From(ReadKept, Unreachable, collapse={'found': (Kept,), 'lost': (Unreachable,)})\n\n"
        "    def result(self) -> Found | Lost:\n        return Found() if self.kept == 'found' else Lost()\n\n"
        "class Seen(Answer, code=200):\n    pass\n\n"
        "class Down(Answer, code=503):\n    pass\n\n"
        "class LookUp(Endpoint):\n"
        "    route = 'GET /look'\n"
        "    calls = (Call(Tally),)\n"
        "    look: Found | Lost = From(Look)\n\n"
        "    def result(self) -> Seen | Down:\n"
        "        match self.look:\n"
        "            case Found():\n                return Seen()\n"
        "            case Lost():\n                return Down()\n"
    ),
}


class HeardStack(Stack):
    heard: tuple[tuple[str, str], ...] = ()

    def behind(self, address: str) -> Part:
        return Part(address, address, "")

    def calls(self, since: int = 0) -> list[dict[str, Any]]:
        return [{"caller": "desk", "service": "store", "method": method, "path": path} for method, path in self.heard]


def report_of(root: Path, *heard: tuple[str, str], parts: dict[str, Part] | None = None, files: dict[str, str] = FILES) -> Report:
    stack = HeardStack(root / "stack.yml", {}, root)
    stack.parts = parts or {}
    stack.heard = heard
    report = Report("services.callwork.desk", "local", lambda _: None)
    probes_of(Player(lay_typed(root, "callwork", files), stack, report), report.module).calls()
    return report


def test_calls_a_typed_book_states_are_no_finding(tmp_path: Path) -> None:
    report = report_of(tmp_path, ("GET", "/kept/7"), ("POST", "/tally"))

    assert (report.findings, report.notes) == ([], [])


def test_a_call_a_gateway_passed_on_with_its_prefix_is_the_call_the_book_states(tmp_path: Path) -> None:
    door = Part("door", "door", "", forwards={"/api": "store"})

    report = report_of(tmp_path, ("GET", "/api/kept/7"), ("POST", "/api/tally"), parts={"door": door})

    assert (report.findings, report.notes) == ([], [])


def test_a_call_no_typed_surface_states_is_a_finding(tmp_path: Path) -> None:
    report = report_of(tmp_path, ("POST", "/tally"), ("DELETE", "/kept/7"))

    assert [each.service for each in report.findings] == ["asked it DELETE /kept/7"]


def test_a_stated_call_nothing_made_is_named(tmp_path: Path) -> None:
    report = report_of(tmp_path, ("GET", "/kept/7"))

    assert [(each.element, each.service) for each in report.findings] == [("Tally", "nothing made desk call it")]


PAGE = (
    "from ostler.servicebook import Interaction, Part, Screen\n"
    "from services.callwork.store.keep import ReadKept, Tally\n\n"
    "class Kept(Screen):\n    path = '/'\n    reads = (ReadKept,)\n    count = Part('button', 'Count')\n\n"
    "class Count(Interaction):\n    on = Kept\n    touches = (Kept.count,)\n    sends = Tally\n"
)


def test_a_call_a_screen_or_an_interaction_names_by_its_operation_is_stated(tmp_path: Path) -> None:
    files = {name: text for name, text in FILES.items() if name != "desk/look.py"} | {"desk/page.py": PAGE}

    report = report_of(tmp_path, ("GET", "/kept/7"), ("POST", "/tally"), ("DELETE", "/kept/7"), files=files)

    assert [each.service for each in report.findings] == ["asked it DELETE /kept/7"]
