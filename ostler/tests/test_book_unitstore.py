from __future__ import annotations

from pathlib import Path

import pytest

from ostler.book import unitstore
from ostler.book.codeunits import Unit

GO_FILE = "package a\n\nfunc One() int {\n\treturn two()\n}\n\nfunc two() int {\n\treturn 2\n}\n"


@pytest.fixture
def reads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.setenv("OSTLER_INDEX_DIR", str(tmp_path / "kept"))
    real, seen = unitstore.parsed, list[str]()

    def counted(path: str, source: str) -> Unit:
        seen.append(path)
        return real(path, source)

    monkeypatch.setattr(unitstore, "parsed", counted)
    return seen


@pytest.mark.parametrize(("path", "source"), [
    ("a.go", GO_FILE),
    ("a.ts", "import { b } from './b'\nexport function one() {\n  return b()\n}\n"),
    ("a.py", "from b import c\n\n\ndef one():\n    return c()\n"),
    ("a.dart", "import 'b.dart';\n\nint one() => two();\n"),
])
def test_a_file_read_before_comes_back_the_same_without_a_second_read(reads: list[str], path: str, source: str) -> None:
    first = unitstore.unit_of(path, source)
    assert first.symbols
    assert unitstore.unit_of(path, source) == first
    assert reads == [path]


def test_a_changed_file_is_read_again(reads: list[str]) -> None:
    unitstore.unit_of("a.go", GO_FILE)
    after = unitstore.unit_of("a.go", GO_FILE.replace("return 2", "return 3"))
    assert any("3" in symbol.text for symbol in after.symbols)
    assert reads == ["a.go", "a.go"]


def test_the_same_text_at_another_path_is_read_as_its_own_file(reads: list[str]) -> None:
    unitstore.unit_of("a.go", GO_FILE)
    assert unitstore.unit_of("b.go", GO_FILE).path == "b.go"
    assert reads == ["a.go", "b.go"]


def test_a_changed_parser_reads_every_file_again(reads: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    unitstore.unit_of("a.go", GO_FILE)
    monkeypatch.setattr(unitstore, "parser_digest", lambda: "another parser")
    unitstore.unit_of("a.go", GO_FILE)
    assert reads == ["a.go", "a.go"]


def test_a_store_that_cannot_be_written_still_reads(tmp_path: Path, reads: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("OSTLER_INDEX_DIR", str(tmp_path / "file"))
    assert unitstore.unit_of("a.go", GO_FILE).symbols
    assert unitstore.unit_of("a.go", GO_FILE).symbols
    assert reads == ["a.go", "a.go"]
