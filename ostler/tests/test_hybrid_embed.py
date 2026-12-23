from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from ostler import index
from ostler.cli import main
from ostler.hybrid import search as hybrid
from ostler.hybrid.ranking import PASSAGE_BODY
from ostler.hybrid.store import VectorStore, store_path
from ostler.hybrid.topup import BATCH, top_up
from ostler.textanswers import NEAREST
from ostler.textindex import TextIndex

from conftest import write
from hybrid_double import WordCountEncoder, row
from test_textindex import notes

SHOP = [
    row("ReturnWindow", "A customer is reimbursed when the parcel comes back inside thirty days."),
    row("SignIn", "The password is checked against the stored credentials."),
    row("MonthlyBill", "Billing runs on the first day and each charge lists its lines."),
]


@pytest.fixture
def store(tmp_path: Path) -> Iterator[VectorStore]:
    kept = VectorStore.open(tmp_path / "vectors.sqlite")
    yield kept
    kept.close()


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config/config.toml"))
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv(index.INDEX_DIR_ENV, str(tmp_path / "resolved-index"))
    return tmp_path


@pytest.fixture
def encoder(monkeypatch: pytest.MonkeyPatch) -> WordCountEncoder:
    double = WordCountEncoder()
    monkeypatch.setattr(hybrid, "encoder", lambda: double)
    return double


def entries(rows: list) -> list:
    ti = TextIndex.of(rows)
    try:
        return ti.entries(head=PASSAGE_BODY)
    finally:
        ti.close()


def test_a_second_pass_embeds_nothing(store: VectorStore):
    double = WordCountEncoder()

    first = top_up(entries(SHOP), double, store)
    second = top_up(entries(SHOP), double, store)

    assert (first.entries, first.passages, first.embedded) == (3, 3, 3)
    assert second.embedded == 0
    assert len(double.embedded) == 3


def test_an_edited_entry_is_the_one_embedded_again(store: VectorStore):
    double = WordCountEncoder()
    top_up(entries(SHOP), double, store)
    edited = [SHOP[0], replace(SHOP[1], body="The password is checked and the login is counted."), SHOP[2]]

    report = top_up(entries(edited), double, store)

    assert report.embedded == 1
    assert "login is counted" in double.embedded[-1]


def test_an_edit_past_the_head_of_the_text_embeds_nothing(store: VectorStore):
    double = WordCountEncoder()
    long = replace(SHOP[0], body="word " * 300)
    top_up(entries([long]), double, store)

    report = top_up(entries([replace(long, body=long.body + "a late change")]), double, store)

    assert report.embedded == 0


def test_two_entries_with_one_text_are_embedded_once(store: VectorStore):
    double = WordCountEncoder()
    twin = replace(SHOP[0], node="services.other/ReturnWindow", path="services.other/ReturnWindow")

    report = top_up(entries([SHOP[0], twin]), double, store)

    assert (report.entries, report.passages, report.embedded) == (2, 1, 1)


def test_a_stopped_pass_keeps_the_batches_it_finished(store: VectorStore):
    class Stops(WordCountEncoder):
        def passages(self, texts: Sequence[str]) -> list[bytes]:
            if self.embedded:
                raise KeyboardInterrupt
            return super().passages(texts)

    rows = [row(f"Rule{n}", f"refund number {n}") for n in range(BATCH + 4)]
    with pytest.raises(KeyboardInterrupt):
        top_up(entries(rows), Stops(), store)

    report = top_up(entries(rows), WordCountEncoder(), store)

    assert report.embedded == 4


def test_a_pass_reports_its_progress(store: VectorStore):
    seen: list[tuple[int, int]] = []
    rows = [row(f"Rule{n}", f"refund number {n}") for n in range(BATCH + 4)]

    top_up(entries(rows), WordCountEncoder(), store, lambda done, total: seen.append((done, total)))

    assert seen == [(BATCH, BATCH + 4), (BATCH + 4, BATCH + 4)]


def test_index_embed_refuses_on_a_machine_with_no_runtime(repo: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    monkeypatch.setitem(sys.modules, "onnxruntime", None)

    assert main(["-C", str(repo), "index", "embed"]) == 2

    err = capsys.readouterr().err
    assert "search by meaning needs" in err
    assert "onnxruntime" in err
    assert "vectors extra" in err
    assert not store_path().exists()


def test_index_embed_then_search_finds_a_note_by_its_meaning(repo: Path, home: Path, encoder: WordCountEncoder, capsys):
    write(notes(repo) / "returns.md", "# Returns\n\nA customer is reimbursed when the parcel comes back.\n")
    write(notes(repo) / "labels.md", "# Labels\n\nThe label prints the parcel weight.\n")

    assert main(["-C", str(repo), "search", "money refund", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []

    assert main(["-C", str(repo), "index", "embed", "--json"]) == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["embedded"] == report["passages"] > 0
    assert report["encoder"] == "word-count@1"
    assert report["store"] == str(home / "cache" / "ostler-vectors" / "vectors.sqlite")
    assert f"embedded {report['embedded']} of {report['embedded']}" in captured.err

    assert main(["-C", str(repo), "search", "money refund", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)[0]["node"].endswith("notes/returns")
    assert captured.err == f"ostler search: {NEAREST}\n"

    assert main(["-C", str(repo), "index", "embed", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["embedded"] == 0


def test_a_search_embeds_the_few_entries_that_changed_since_the_pass(repo: Path, home: Path, encoder: WordCountEncoder, capsys):
    write(notes(repo) / "returns.md", "# Returns\n\nA customer is reimbursed when the parcel comes back.\n")
    assert main(["-C", str(repo), "index", "embed"]) == 0
    write(notes(repo) / "labels.md", "# Labels\n\nThe label prints the parcel weight.\n")
    capsys.readouterr()

    assert main(["-C", str(repo), "search", "parcel weight", "--json"]) == 0
    captured = capsys.readouterr()

    assert json.loads(captured.out)[0]["node"].endswith("notes/labels")
    assert captured.err == ""
    assert main(["-C", str(repo), "index", "embed", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["embedded"] == 0


def test_a_machine_that_lost_its_encoder_searches_by_words_as_before(repo: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    write(notes(repo) / "returns.md", "# Returns\n\nA customer is reimbursed when the parcel comes back.\n")
    assert main(["-C", str(repo), "search", "parcel", "--json"]) == 0
    before = capsys.readouterr()
    monkeypatch.setattr(hybrid, "encoder", WordCountEncoder)
    assert main(["-C", str(repo), "index", "embed"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(hybrid, "encoder", lambda: None)

    assert main(["-C", str(repo), "search", "parcel", "--json"]) == 0
    after = capsys.readouterr()

    assert (after.out, after.err) == (before.out, before.err)
    assert main(["-C", str(repo), "search", "money refund", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []


def test_a_second_checkout_of_the_same_text_embeds_nothing(repo: Path, home: Path, tmp_path_factory, encoder: WordCountEncoder, capsys):
    write(notes(repo) / "returns.md", "# Returns\n\nA customer is reimbursed when the parcel comes back.\n")
    assert main(["-C", str(repo), "index", "embed", "--json"]) == 0
    first = json.loads(capsys.readouterr().out)
    second = tmp_path_factory.mktemp("second")
    shutil.copytree(repo, second, dirs_exist_ok=True, ignore=shutil.ignore_patterns("cache", "resolved-index", "config"))

    assert main(["-C", str(second), "index", "embed", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)

    assert first["embedded"] > 0
    assert (report["passages"], report["embedded"]) == (first["passages"], 0)
