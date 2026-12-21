"""A part keeps the name its screen gives it, whatever else refers to it."""

from __future__ import annotations

from ostler.servicebook import asking, words


class Listing(words.Screen):
    row = words.Part("row")
    settings = words.Part("button", "Settings")


class Pick(words.Interaction):
    on = Listing
    touches = Listing.row


def test_a_part_named_alone_in_touches_keeps_its_name() -> None:
    assert (Listing.row.name, Listing.row.owner) == ("row", Listing)


def test_a_part_named_settings_is_no_setting_of_its_screen() -> None:
    assert asking.settings(Listing) == {}
