"""`ostler book stamp` records how far the code was read for each claim, and `stale` and `verified` hold the book to it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from book_fakes import app_repo, book_command, commit_files, sourced_book
from ostler.book import staleness

GO = {
    "go.mod": "module example.com/shelf\n\ngo 1.22\n",
    "remove.go": "package shelf\n\nfunc Remove(s Store, id string) error {\n\tif !valid(id) {\n\t\treturn nil\n\t}\n\treturn s.Drop(id)\n}\n",
    "rules.go": "package shelf\n\nfunc valid(id string) bool {\n\treturn len(id) > 3\n}\n\nfunc stray() int {\n\treturn 1\n}\n",
    "store.go": "package shelf\n\ntype Store interface {\n\tDrop(id string) error\n}\n\ntype Disk struct{}\n\nfunc (d *Disk) Drop(id string) error {\n\treturn erase(id)\n}\n",
    "erase.go": "package shelf\n\nfunc erase(id string) error {\n\treturn nil\n}\n",
    "put.go": "package shelf\n\nfunc Put(id string) string {\n\treturn id\n}\n",
}
BOOK: dict[str, tuple[str, ...]] = {"RemoveItem": ("remove.go::Remove",), "PutItem": ("put.go::Put",)}
type Book = Callable[..., tuple[int, str]]


@pytest.fixture
def where(tmp_path: Path) -> Path:
    return app_repo(tmp_path, GO)[0]


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str], where: Path) -> Book:
    monkeypatch.setattr(staleness, "load_decisions", lambda name: [])

    def run(name: str, *flags: str, names: dict[str, tuple[str, ...]] = BOOK) -> tuple[int, str]:
        return book_command(monkeypatch, tmp_path, sourced_book(names), capsys, name, "services.shelf", *flags, "--app", str(where))

    return run


@pytest.fixture
def audited(book: Book) -> Book:
    assert book("verified")[0] in (0, 1)
    code, out = book("stamp", "--audited")
    assert code == 0, out
    return book


def change(where: Path, name: str, old: str, new: str, message: str = "change") -> str:
    text = (where / name).read_text()
    assert old in text
    return commit_files(where, {name: text.replace(old, new)}, message)


def section(out: str, title: str) -> list[str]:
    return out.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0].splitlines()


def stamps(tmp_path: Path) -> dict[str, list[str]]:
    return {row.split("\t")[0]: row.split("\t")[1:] for row in (tmp_path / "STAMPS").read_text().splitlines()}


def test_a_changed_helper_lists_the_claim_that_calls_it_and_names_the_helper(audited, where):
    commit = change(where, "rules.go", "> 3", "> 5")
    code, out = audited("stale")
    assert code == 1
    assert section(out, "Stale elements") == [f"- RemoveItem: remove.go::Remove (1 commits: {commit})", "    changed rules.go::valid"]
    assert "rules.go" not in out.split("## Changed files no element names")[1]


def test_a_change_behind_an_interface_lists_the_claim_that_calls_the_interface(audited, where):
    change(where, "erase.go", "return nil", "panic(id)")
    assert "    changed erase.go::erase" in section(audited("stale")[1], "Stale elements")


@pytest.mark.parametrize(("name", "old", "new"), [
    ("rules.go", "func valid", "// valid says if an id can be read\nfunc valid"),
    ("rules.go", "return len(id) > 3", "return   len(id)  >  3"),
])
def test_a_comment_or_a_layout_change_leaves_every_claim_read(audited, where, name, old, new):
    change(where, name, old, new)
    assert section(audited("stale")[1], "Stale elements") == []


def test_a_changed_function_no_claim_reaches_is_still_listed_as_unnamed(audited, where):
    change(where, "rules.go", "return 1", "return 2")
    code, out = audited("stale")
    assert code == 1
    assert section(out, "Stale elements") == []
    assert "rules.go::stray" in out


def test_verified_refuses_until_the_changed_claim_is_read_and_stamped(audited, where, tmp_path):
    before = stamps(tmp_path)
    change(where, "rules.go", "> 3", "> 5")
    code, out = audited("verified")
    assert (code, "changed rules.go::valid" in out) == (1, True)
    assert stamps(tmp_path) == before
    code, out = audited("stamp", "RemoveItem")
    assert code == 0, out
    assert audited("verified")[0] == 0
    assert section_is_clean(audited("stale"))


def section_is_clean(said: tuple[int, str]) -> bool:
    return said[0] == 0 and said[1].rstrip().endswith("nothing stale")


def test_stamp_moves_the_claims_whose_code_did_not_change_and_keeps_the_others(audited, where, tmp_path):
    before = stamps(tmp_path)
    change(where, "rules.go", "> 3", "> 5")
    code, out = audited("stamp")
    after = stamps(tmp_path)
    assert (code, "1 of 2 claims read" in out) == (1, True)
    assert after["RemoveItem"] == before["RemoveItem"]
    assert after["PutItem"][1] != before["PutItem"][1]
    assert after["PutItem"][2] == before["PutItem"][2]


def test_a_helper_taken_from_another_package_lists_the_claim(audited, where):
    change(where, "erase.go", "package shelf\n", "package shelf\n\nimport disk \"example.com/one\"\n")
    change(where, "erase.go", "return nil", "return disk.Wipe(id)")
    audited("stamp", "--audited")
    change(where, "erase.go", "example.com/one", "example.com/two")
    assert "    changed erase.go::erase" in section(audited("stale")[1], "Stale elements")


def test_the_first_stamp_takes_an_audit(book, tmp_path):
    code, out = book("stamp")
    assert (code, "--audited" in out) == (2, True)
    assert not (tmp_path / "STAMPS").exists()


def test_an_audit_goes_on_element_by_element_and_verifies_only_once_every_claim_is_read(book):
    code, out = book("stamp", "RemoveItem")
    assert (code, "    never read: no stamp" in out) == (1, True)
    assert book("verified")[0] == 1
    rest = {line[2:].partition(":")[0] for line in out.splitlines() if line.startswith("- ")}
    assert rest == set(BOOK) - {"RemoveItem"}
    assert book("stamp", *sorted(rest))[0] == 0
    assert book("verified")[0] == 0


def test_a_pointer_to_no_symbol_is_refused_and_never_stamped(book, tmp_path):
    names = {**BOOK, "RestockItem": ("remove.go::Restock",)}
    code, out = book("stamp", "--audited", names=names)
    assert (code, "no such symbol: RestockItem: remove.go::Restock" in out) == (1, True)
    assert "RestockItem" not in stamps(tmp_path)


def test_a_claim_the_book_gained_since_the_audit_is_listed_as_never_read(audited):
    out = audited("stale", names={**BOOK, "RestockItem": ("erase.go::erase",)})[1]
    assert section(out, "Stale elements")[1] == "    never read: no stamp"


def test_stamp_refuses_an_element_the_book_does_not_claim(audited, tmp_path):
    before = stamps(tmp_path)
    assert audited("stamp", "Nothing")[0] == 2
    assert stamps(tmp_path) == before


def test_verified_under_a_story_waits_only_on_the_claims_the_story_changed(audited, where, tmp_path):
    change(where, "put.go", "return id", "return id + id", "feat: x\n\nStory: ACME-1")
    change(where, "rules.go", "> 3", "> 5", "feat: y\n\nStory: ACME-2")
    code, out = audited("verified", "--story", "ACME-1")
    assert (code, "PutItem" in out, "RemoveItem" in out) == (1, True, False)
    audited("stamp", "PutItem")
    code, out = audited("verified", "--story", "ACME-1")
    assert (code, out.startswith("not stamped")) == (0, True)


def test_stale_under_a_story_honours_stamps_and_scopes_to_the_storys_files(audited, where):
    change(where, "put.go", "return id", "return id + id", "feat: x\n\nStory: ACME-1")
    change(where, "rules.go", "> 3", "> 5", "feat: y\n\nStory: ACME-2")
    code, out = audited("stale", "--story", "ACME-1")
    assert (code, "PutItem" in out, "RemoveItem" in out) == (1, True, False)
    audited("stamp", "PutItem")
    code, out = audited("stale", "--story", "ACME-1")
    assert (code, "nothing stale" in out) == (0, True)
