import re

import pytest

from layered_breaks import folder, joined, replaced
from ostler.layered.checking import findings

CRUD, LENDER, NOTES, SIGNIN = map(joined, ("crud", "lender", "notes", "signin"))


def line_out(book, start):
    came, count = re.subn(rf"^    {re.escape(start)}.*\n", "", book, count=1, flags=re.M)
    assert count == 1, start
    return came


CASES = {
    "nothing before the addresses": (line_out(CRUD, 'under = ""'), "nobody says `under` for GetNote and 4 more"),
    "another method": (line_out(CRUD, "other_method ="), "nobody says `other_method`"),
    "a page of another site": (line_out(CRUD, "origins ="), "nobody says `origins`"),
    "a body": (line_out(CRUD, "body = Body"), "nobody says `body` for PutNote and 1 more"),
    "a name twice": (line_out(SIGNIN, "again ="), "nobody says `again` for ComesBack"),
    "options": (line_out(LENDER, "options ="), "nobody says `options` for LendCommand and 1 more"),
    "a body that is half said": (replaced(CRUD, " after=BadBody,", ""), "Body() does not say after"),
    "a longest body with no refusal": (replaced(CRUD, ", too_large=TooMuch", ""), "says `too_large`"),
    "a refusal nobody answers": (re.sub(r"BadBody: Shows\(call, status=400.*\n\s*", "", CRUD, count=1), "does not say what BadBody gives, an end of `body`"),
    "an address that is no start": (replaced(CRUD, 'under = ""', 'under = "api/"'), "is the start of an address"),
    "a word that answers something else": (replaced(CRUD, 'origins = "not looked at"', 'origins = "any"'), "EveryCall.origins is no answer to"),
    "a start": (replaced(CRUD, '"start": "it prints nothing and needs nothing to start",\n               ', ""), "nobody says what the app does and prints when it starts"),
    "a reason that is none": (replaced(CRUD, '"it prints no line while it runs"', '"none"'), "nobody says why there is no logs"),
    "settings that are there": (replaced(NOTES, 'without = {', 'without = {"settings": "it has none at all", '), "says there is no settings, and the book states it"),
    "an end with no reason": (replaced(CRUD, 'address = "GET /notes"; open_to', 'unplayed = {StoreDown: "no"}; address = "GET /notes"; open_to'), "GetNotes.unplayed, StoreDown: nobody says why"),
    "a store shared with nobody": (replaced(CRUD, "At(store)", 'At(store, product="Acme Rows")'), "Say both product= and shared_with="),
}


@pytest.mark.parametrize("left_out", sorted(CASES))
def test_a_book_that_passes_over_what_its_entries_share_is_refused(left_out, tmp_path):
    book, says = CASES[left_out]
    folder(book, tmp_path / "book")
    found = findings(tmp_path / "book")

    assert any(says in line for line in found), found


def test_a_store_another_app_uses_names_its_product(tmp_path):
    folder(replaced(CRUD, "At(store)", 'At(store, product="Acme Rows", shared_with="the web app")'), tmp_path / "book")

    assert findings(tmp_path / "book") == []
