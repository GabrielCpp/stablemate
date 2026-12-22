"""Which part of a book each text on a phone is, when its tree names no role for it."""

from __future__ import annotations

from ostler.book.nodes import Node
from ostler.servicebook import Part, phones
from ostler.servicebook.seen import Seen, stands_in


def test_a_text_is_the_part_that_names_it_best_and_not_the_first_a_blank_lets_in() -> None:
    parts = [Part("button", "{article} {topic}"), Part("button", "{title}, {status}, {topic}"), Part("heading", "Sign in"), Part("text", "{model} {tag} · {place} until {day}")]
    screen = [Node("", (name,), "View", (0, 0, 9, 9), True, name) for name in ("Sign in", "ThinkBook LT-1002 · Paris, 7A until May 3, 2027", "Hi")]

    assert [each.role for each in phones.seen_of(screen, parts)] == ["heading", "text", "text"]


def test_a_text_named_like_a_button_of_another_screen_is_the_heading_and_a_choice_is_a_radio() -> None:
    screen = [Node("", (name,), kind, (0, 0, 9, 9), True, name) for name, kind in (("New ticket", "View"), ("New ticket", "Button"), ("Low", "RadioButton"))]

    assert [each.role for each in phones.seen_of(screen, [Part("button", "New ticket"), Part("heading", "New ticket")])] == ["heading", "button", "radio"]


def test_a_filled_field_keeps_its_label_as_its_name_and_holds_what_was_typed() -> None:
    typed = Node("", ("Printer jams", "Title"), "EditText", (0, 0, 9, 9), True, "Printer jams")
    blank = Node("", ("Description",), "EditText", (0, 9, 9, 18), True, "")

    assert [(each.name, each.value) for each in phones.seen_of([typed, blank], [])] == [("Title", "Printer jams"), ("Description", "")]


def test_a_control_a_shown_part_names_is_not_a_vaguer_part_the_case_leaves_out() -> None:
    photo, article = Part("button", "Add a photo"), Part("button", "{article} {topic}")

    assert not stands_in(article, [photo], [Seen("button", "Add a photo")])
    assert stands_in(article, [photo], [Seen("button", "Add a photo"), Seen("button", "Reset it Access")])


def test_a_text_that_only_a_vague_button_and_a_vague_text_fit_is_the_text() -> None:
    parts = [Part("button", "{article} {topic}"), Part("text", "{told}"), Part("button", "Sign in"), Part("button", "Reset {what}")]
    screen = [Node("", (name,), "View", (0, 0, 9, 9), True, "") for name in ("Printer jams 1", "Sign in")]
    assert [each.role for each in phones.seen_of(screen, parts)] == ["text", "button"]
    assert [each.role for each in phones.seen_of(screen[:1], parts[:1])] == ["button"]
