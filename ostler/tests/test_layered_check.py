import pytest

from layered_breaks import BOOKS, CASES, REASONS, folder
from ostler.layered.checking import findings


@pytest.mark.parametrize("name", sorted(p.name for p in BOOKS.iterdir() if (p / "service.py").exists()))
def test_a_sample_book_has_no_finding(name):
    assert findings(BOOKS / name) == []


@pytest.mark.parametrize("broken", sorted(CASES))
def test_a_broken_book_is_refused_for_what_is_broken(broken, tmp_path):
    book = tmp_path / "book"
    folder(CASES[broken], book)

    assert any(REASONS[broken] in line for line in findings(book))
