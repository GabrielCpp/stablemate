"""The words of a question become expressions the index can match."""

from __future__ import annotations

import pytest

from ostler import textquery

SAME = [["parcel", "shipping box"], ["mot de passe", "password"], ["entrée", "way in"]]


@pytest.mark.parametrize(("asked", "told"), [
    ("where is the parcel", ['"parcel"*']),
    ("où est le colis", ['"colis"*']),
    ("who may do this", ['"who"', '"may"', '"do"', '"this"*']),
    ("pay an odd bill", ['"pay"', '"odd"', '"bill"*']),
])
def test_a_question_is_about_its_long_words_unless_it_has_none(asked: str, told: list[str]) -> None:
    assert textquery.words_told(asked) == told


@pytest.mark.parametrize("asked", ["parcel", "Parcels", "shipping box", "shipping boxes"])
def test_each_word_of_a_group_asks_for_the_whole_group(asked: str) -> None:
    assert textquery.words_told(asked, SAME) == ['("parcel"* OR "shipping box"*)']


def test_a_phrase_of_small_words_is_read_as_one_thing() -> None:
    assert textquery.words_told("changer mon mot de passe", SAME) == ['"changer"*', '("mot de passe"* OR "password"*)']


def test_a_group_is_matched_with_or_without_its_accents() -> None:
    assert textquery.words_told("entree", SAME) == ['("entrée"* OR "way in"*)']


def test_every_word_is_asked_before_all_but_one_and_then_any() -> None:
    assert textquery.expressions("send blue parcels") == [
        '"send"* AND "blue"* AND "parcels"*',
        '("send"* AND "blue"*) OR ("send"* AND "parcels"*) OR ("blue"* AND "parcels"*)',
        '"send"* OR "blue"* OR "parcels"*',
    ]
    assert textquery.expressions("parcel") == ['"parcel"*']
