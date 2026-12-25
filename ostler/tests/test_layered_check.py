import pytest

from layered_breaks import BOOKS, CASES, PARTED, REASONS, folder
from ostler import words
from ostler.layered.checking import findings
from ostler.layered.wiring import covers


@pytest.mark.parametrize("name", sorted(p.name for p in BOOKS.iterdir() if (p / "service.py").exists()))
def test_a_sample_book_has_no_finding(name):
    assert findings(BOOKS / name) == []


def test_a_part_of_one_page_keeps_its_values_controls_and_acts_in_its_file(tmp_path):
    folder(PARTED, tmp_path / "book")

    assert findings(tmp_path / "book") == []


@pytest.mark.parametrize("broken", sorted(CASES))
def test_a_broken_book_is_refused_for_what_is_broken(broken, tmp_path):
    book = tmp_path / "book"
    folder(CASES[broken], book)

    assert any(REASONS[broken] in line for line in findings(book))


@pytest.mark.parametrize(("address", "met"), [("DELETE /admin/users", True), ("/admin/", True), ("GET /api/admin/users", False)])
def test_a_gate_over_the_start_of_an_address_meets_only_what_starts_so(address, met):
    gate = type("AdminOnly", (words.Around,), {"entries": "/admin/", "on": words.call})
    entry = type("Users", (words.Entry,), {"on": words.call, "address": address})

    assert covers(gate, entry) is met
