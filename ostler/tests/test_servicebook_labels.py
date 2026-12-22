"""A label that holds nothing speaks for the boxes under it."""

from __future__ import annotations

from ostler.book.nodes import Node
from ostler.servicebook import Part, phones
from ostler.servicebook.seen import placed


def labelled() -> list[Node]:
    out: list[Node] = []
    for at, name in enumerate(("Ticket assigned", "New comments", "Reports")):
        out.append(Node("", (name,), "View", (40, 200 * at, 300, 200 * at + 40), True, name))
        out += [Node("", (box,), "CheckBox", (40 + 200 * place, 200 * at + 50, 200 + 200 * place, 200 * at + 150), True, box,
                     checked=(at, box) == (0, "Text")) for place, box in enumerate(("Push", "Text"))]
    return out


def test_a_box_under_a_label_that_holds_nothing_belongs_to_that_label() -> None:
    notice = Part("text", "{notice}")
    text = Part("checkbox", "Text", inside=notice)
    seen = phones.seen_of(labelled(), [notice, text])

    assert len(placed(text, seen)) == 3
    for name, ticked in (("Ticket assigned", True), ("New comments", False), ("Reports", False)):
        found = placed(Part("checkbox", "Text", inside=Part("text", name)), seen)
        assert [("checked" in each.states) for each in found] == [ticked]
    assert not placed(Part("checkbox", "In app", inside=notice), seen)
    assert not placed(Part("checkbox", "Text", inside=Part("checkbox", "Push")), seen)
