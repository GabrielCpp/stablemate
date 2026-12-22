"""What a scenario reads of a desktop window's text boxes."""

from __future__ import annotations

from ostler.book.desktop import Accessible
from ostler.servicebook.windows import seen_of


def box(name: str, kind: str, text: str) -> Accessible:
    return Accessible(name, (name,), kind, (0, 0, 1, 1), True, text, (), kind)


def test_a_text_box_gives_a_scenario_what_it_holds_and_a_label_holds_nothing_of_its_own() -> None:
    seen = seen_of([box("Find", "entry", "lost"), box("Saved", "label", "Saved")], [])

    assert [each.value for each in seen] == ["lost", ""]
