"""A part that follows what the server holds: a card for each entry of a list, and what a page shows with it or in its place."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from servicebook_frames import judged, lay_shell
from ostler.servicebook.cases import Reader
from ostler.servicebook.following import unlisted
from ostler.servicebook.loading import Library
from ostler.servicebook.values import Mismatch

API = '''
from ostler.servicebook import Answer, Endpoint, Field, Listed, Record

class Device(Record):
    """A machine a person holds."""
    model = Field(str)
    tag = Field(str)

class Lent(Answer, code=200):
    devices: Listed = Listed(Device)

class GetDevices(Endpoint):
    """Lists what a person holds."""
    route = "GET /plan"
    source = "api/devices.py::get"

    def result(self) -> Lent:
        return Lent()
'''

SCREEN = '''
from ostler.servicebook import Call, Part, Screen, Shows
from services.acme.api.devices import GetDevices

class Devices(Screen):
    """Lists what a person holds, or says there is nothing."""
    path = "/devices"
    reads = (Call(GetDevices),)
    title = Part("heading", "My devices")
    device = Part("article", "{model} {tag}", lists="LIST")
    report = Part("button", "Report", inside=device)
    count = Part("heading", "On loan", when=device)
    nobody = Part("paragraph", "Nothing on loan.", unless=device)
    source = "web/devices.tsx::Devices"

    def result(self) -> Shows:
        return Shows(self.title, self.device, self.count, self.nobody)
'''

TITLE = '- heading "My devices"\n'
LOAN = '- heading "On loan"\n'
NOBODY = "- paragraph: Nothing on loan.\n"
ONE = {"devices": [{"model": "ThinkPad", "tag": "T-1"}]}
TWO = {"devices": [*ONE["devices"], {"model": "Pixel", "tag": "T-2"}]}


def card(name: str) -> str:
    return f'- article "{name}":\n  - button "Report"\n'


def shelf(root: Path, listed: str = "devices") -> Library:
    for name, text in {"api/devices.py": API, "web/devices.py": SCREEN.replace("LIST", listed)}.items():
        file = root / "services" / "acme" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return lay_shell(root)


@pytest.mark.parametrize(("reply", "look"), [
    (ONE, TITLE + LOAN + card("ThinkPad T-1")),
    (TWO, TITLE + LOAN + card("ThinkPad T-1") + card("Pixel T-2")),
    ({"devices": []}, TITLE + NOBODY),
])
def test_a_page_shows_a_card_for_each_entry_the_server_holds(tmp_path: Path, reply: dict[str, Any], look: str) -> None:
    judged(shelf(tmp_path), reply, look, at="Devices")


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (ONE, TITLE + LOAN, 'shows article "{model} {tag}"'),
    (ONE, TITLE + LOAN + card("ThinkPad T-9"), 'shows article "ThinkPad T-1"'),
    (TWO, TITLE + LOAN + card("ThinkPad T-1"), 'shows article "Pixel T-2"'),
    (ONE, TITLE + LOAN + card("ThinkPad T-1") + card("Pixel T-2"), "one for each of devices"),
    (ONE, TITLE + card("ThinkPad T-1"), 'shows heading "On loan"'),
    (ONE, TITLE + LOAN + card("ThinkPad T-1") + NOBODY, 'leaves out paragraph "Nothing on loan."'),
    ({"devices": []}, TITLE, 'shows paragraph "Nothing on loan."'),
    ({"devices": []}, TITLE + NOBODY + card("ThinkPad T-1"), 'leaves out article "{model} {tag}"'),
])
def test_a_page_that_strays_from_what_the_server_holds_is_refused(tmp_path: Path, reply: dict[str, Any], look: str, fault: str) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(shelf(tmp_path), reply, look, at="Devices")

    assert fault in str(refused.value)


@pytest.mark.parametrize(("listed", "refused"), [("devices", False), ("device", True)])
def test_a_list_no_answer_of_the_page_gives_is_refused(tmp_path: Path, listed: str, refused: bool) -> None:
    library = shelf(tmp_path, listed)

    told = [each for each in unlisted(library, library.book("services.acme.web"), Reader(library))]

    assert bool(told) is refused, told
