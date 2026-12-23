"""A journey reads what a page keeps in the browser, and holds each record against the Record its state names."""

from __future__ import annotations

from pathlib import Path

import pytest
import test_servicebook_web as web
from ostler.servicebook import InBrowser
from servicebook_desk import Notes

STORES = """
localStorage.setItem("desk-draft", JSON.stringify({kept}))
const opening = indexedDB.open("desk", 3)
opening.onupgradeneeded = () => opening.result.createObjectStore("drafts", {{keyPath: "id"}})
opening.onsuccess = () => setTimeout(() => {{
  const writing = opening.result.transaction("drafts", "readwrite")
  writing.objectStore("drafts").put({kept})
  writing.oncomplete = () => opening.result.close()
}}, 400)
</script>"""
BOOK = {
    "surface/web/drafts.py": """
        from enum import StrEnum
        from ostler.servicebook import Field, InBrowser, Record, State

        class Author(Record):
            \"\"\"Who left the words.\"\"\"
            name = Field(str)

        class Draft(Record):
            \"\"\"The words a writer has not kept yet.\"\"\"
            id = Field(str, least=1)
            text = Field(str)
            by = Field(Author)

        class Drafts(State[Draft, None]):
            \"\"\"The draft this browser holds.\"\"\"
            where = InBrowser("the page's store"WHERE)
            class Value(StrEnum):
                HELD = "held"
        """,
    "proving/drafts.py": """
        from ostler.servicebook import Journey, kept
        from ..model import writer
        from ..surface.web.drafts import Drafts
        from ..surface.web.notes import Compose

        class LeaveADraft(Journey):
            \"\"\"A writer leaves a draft on this browser.\"\"\"
            def steps(self):
                yield Compose.by(writer)
                drafts = yield kept(Drafts, writer, least=LEAST)
                assert [(each.text, each.by.name) for each in drafts] == [("milk", "ana")]
        """,
}
DATABASE = ', database="desk", store="drafts"'


def found(
    root: Path, monkeypatch: pytest.MonkeyPatch, where: str = DATABASE, *, kept: str = '{id: "1", text: "milk", by: {name: "ana"}}', least: int = 1
) -> list[tuple[str, str]]:
    monkeypatch.setattr("ostler.servicebook.keeping.SHOWS_SECONDS", 3)
    monkeypatch.setattr(web, "PAGE", web.PAGE.replace("</script>", STORES.replace("{kept}", kept.replace("{", "{{").replace("}", "}}"))))
    for name, text in BOOK.items():
        monkeypatch.setitem(web.WEB, name, text.replace("WHERE", where).replace("LEAST", str(least)))
    return web.told(web.play(root, monkeypatch, Notes(), journeys=("LeaveADraft",)))


@pytest.mark.parametrize("where", [DATABASE, ', key="desk-draft"'], ids=["database", "local storage"])
def test_a_journey_reads_the_records_the_browser_keeps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    assert found(tmp_path, monkeypatch, where) == []


def test_a_key_the_record_does_not_name_is_a_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    [first, *_] = found(tmp_path, monkeypatch, kept='{id: "1", text: "milk", by: {name: "ana"}, owner: "bo"}')

    assert first[0].startswith("Drafts")
    assert "names no owner" in first[1] and "bo" in first[1]


def test_a_record_inside_a_kept_record_is_judged_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    [first, *_] = found(tmp_path, monkeypatch, kept='{id: "1", text: "milk", by: {name: "ana", phone: "555"}}')

    assert "names no by.phone" in first[1] and "555" in first[1]


def test_fewer_records_than_the_step_waits_for_is_a_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    [first, *_] = found(tmp_path, monkeypatch, least=2)

    assert "keeps 2 or more in the page's store in the browser" in first[1] and "kept 1" in first[1]


def test_a_state_that_names_no_store_cannot_be_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    [first, *_] = found(tmp_path, monkeypatch, "")

    assert "name its Record, and in `InBrowser` its database and store, or its key" in first[1]


@pytest.mark.parametrize("named", [{"database": "desk"}, {"store": "drafts"}, {"database": "desk", "store": "drafts", "key": "draft"}])
def test_a_place_names_a_whole_store_or_a_key(named: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="a database with its store, or a key"):
        InBrowser("the page's store", **named)
