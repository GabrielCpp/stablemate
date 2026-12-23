from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from ostler.hybrid import search as hybrid
from ostler.hybrid.fusion import fuse
from ostler.hybrid.ranking import nearest, passage, question
from ostler.hybrid.store import VectorStore, fingerprint, store_path
from ostler.textindex import TextIndex

from hybrid_double import WordCountEncoder, embed, row

SHOP = [
    row("ReturnWindow", "A customer is reimbursed when the parcel comes back inside thirty days."),
    row("SignIn", "The password is checked against the stored credentials."),
    row("MonthlyBill", "Billing runs on the first day and each charge lists its lines."),
    row("ParcelLabel", "The label prints the parcel weight and the carrier."),
]


@pytest.fixture
def store(tmp_path: Path) -> Iterator[VectorStore]:
    kept = VectorStore.open(tmp_path / "vectors.sqlite")
    yield kept
    kept.close()


@pytest.fixture
def shop() -> Iterator[TextIndex]:
    ti = TextIndex.of(SHOP)
    yield ti
    ti.close()


def titles(hits: list[dict]) -> list[str]:
    return [hit["title"] for hit in hits]


def test_a_thing_ranked_by_both_lists_comes_before_a_thing_ranked_first_by_one():
    order = fuse([["a", "b", "c"], ["b", "d"]])

    assert [thing for thing, _ in order] == ["b", "a", "d", "c"]


def test_the_fused_score_is_one_for_a_thing_first_in_every_list():
    order = dict(fuse([["a", "b"], ["a", "c"]]))

    assert order["a"] == pytest.approx(1.0)
    assert 0.0 < order["c"] == order["b"] < 1.0


def test_things_with_equal_scores_keep_the_order_they_were_first_seen_in():
    assert [thing for thing, _ in fuse([["a"], ["b"]])] == ["a", "b"]


def test_the_nearest_vector_comes_first():
    query = struct.pack("<2f", 1.0, 0.0)
    vectors = [struct.pack("<2f", 0.0, 1.0), struct.pack("<2f", 1.0, 0.0), struct.pack("<2f", 0.6, 0.8)]

    assert nearest(query, vectors) == [1, 2, 0]


def test_a_passage_is_the_names_their_words_and_the_head_of_the_text(shop: TextIndex):
    entry = shop.entries(head=20)[0]

    assert passage(entry) == "ReturnWindow Return Window\nA customer is reimbu"
    assert question("ReturnWindow rule") == "ReturnWindow rule Return Window"


def test_the_store_gives_back_the_vector_kept_for_a_fingerprint(store: VectorStore):
    store.keep("one@1", [(fingerprint("alpha"), b"\x01\x02\x03\x04")])

    assert store.vectors("one@1", [fingerprint("alpha"), fingerprint("beta")]) == {fingerprint("alpha"): b"\x01\x02\x03\x04"}
    assert store.holds("one@1")


def test_vectors_of_two_encoders_never_meet(store: VectorStore):
    store.keep("one@1", [(fingerprint("alpha"), b"\x01\x02\x03\x04")])

    assert store.vectors("two@1", [fingerprint("alpha")]) == {}
    assert not store.holds("two@1")


def test_a_text_kept_twice_is_one_record(tmp_path: Path, store: VectorStore):
    store.keep("one@1", [(fingerprint("alpha"), b"\x01\x02\x03\x04")])
    store.keep("one@1", [(fingerprint("alpha"), b"\x01\x02\x03\x04")])
    again = VectorStore.open(tmp_path / "vectors.sqlite")

    assert len(again.vectors("one@1", [fingerprint("alpha")])) == 1
    again.close()


def test_a_search_creates_no_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path / "cache"))

    assert VectorStore.existing() is None
    assert not store_path().exists()
    assert store_path().parent.parent == tmp_path / "cache"


def test_a_query_that_shares_no_word_with_an_entry_finds_it_by_meaning(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)

    assert shop.search("money refund") == []
    hits = hybrid.search(shop, "money refund", hybrid.Meaning(encoder, store))

    assert titles(hits)[0] == "ReturnWindow"
    assert hits[0]["snippet"].startswith("A customer is reimbursed")
    assert set(hits[0]) == {"root", "type", "node", "path", "anchor", "heading", "title", "score", "snippet"}


def test_a_search_with_no_encoder_gives_the_hits_of_the_word_search(shop: TextIndex):
    for q in ("parcel", "password credentials", "money refund", "ReturnWindow"):
        assert hybrid.search(shop, q, None) == shop.search(q)


def test_a_raw_query_is_ranked_by_words_alone(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)

    hits = hybrid.search(shop, "title: parcel*", hybrid.Meaning(encoder, store), raw=True)

    assert hits == shop.search("title: parcel*", raw=True)
    assert encoder.asked == []


def test_an_entry_found_by_words_and_by_meaning_comes_first(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)

    hits = hybrid.search(shop, "password for the parcel", hybrid.Meaning(encoder, store))

    assert titles(hits)[0] == "SignIn"
    assert hits[0]["score"] == pytest.approx(1.0)
    assert "[password]" in hits[0]["snippet"]
    assert "ParcelLabel" in titles(hits)


def test_a_search_embeds_the_query_once_and_no_entry(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)

    hybrid.search(shop, "MonthlyBill charge", hybrid.Meaning(encoder, store))

    assert encoder.asked == ["MonthlyBill charge Monthly Bill"]
    assert encoder.embedded == []


def test_the_fused_hits_keep_two_of_one_page(store: VectorStore):
    rows = [replace(row(f"Refund{n}", f"A refund of kind {n} is reimbursed.", path="services.shop/refunds"), heading=f"Kind {n}")
            for n in range(4)]
    rows.append(row("Repay", "The customer gets money back.", path="services.shop/repay"))
    ti = TextIndex.of(rows)
    encoder = WordCountEncoder()
    embed(ti, store, encoder)

    hits = hybrid.search(ti, "refund", hybrid.Meaning(encoder, store))

    assert [hit["path"] for hit in hits].count("services.shop/refunds") == 2
    assert "Repay" in titles(hits)
    ti.close()


def test_a_filter_narrows_both_rankings(store: VectorStore):
    ti = TextIndex.of([row("Repay", "The customer gets money back."),
                       row("RepayScreen", "Shows the refund and the money.", kind="screen")])
    encoder = WordCountEncoder()
    embed(ti, store, encoder)

    hits = hybrid.search(ti, "reimbursed", hybrid.Meaning(encoder, store), etype="screen")

    assert titles(hits) == ["RepayScreen"]
    ti.close()


def test_an_entry_with_no_vector_is_still_found_by_its_words_and_the_search_says_so(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)
    others = [row(f"Carrier{at}", f"Another parcel waits at the desk of carrier {at}.") for at in range(hybrid.CAUGHT_UP)]
    grown = TextIndex.of([*SHOP, row("Carrier", "The carrier collects each parcel at noon, " + "whatever the weather is, " * 5), *others])
    said: list[str] = []

    hits = hybrid.search(grown, "carrier noon", hybrid.Meaning(encoder, store), notice=said.append)

    assert titles(hits)[0] == "Carrier"
    assert titles(grown.search("carrier noon"))[0] == "Carrier"
    assert len(encoder.embedded) == hybrid.CAUGHT_UP
    assert said == [f"1 of {5 + hybrid.CAUGHT_UP} entries have no vector and are ranked by words alone: run `ostler index embed`"]


def test_a_plan_record_with_no_vector_raises_no_notice(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    embed(shop, store, encoder)
    grown = TextIndex.of([*SHOP, row("ship-labels", "Print the parcel label.", root="epics", kind="story")])
    said: list[str] = []

    hits = hybrid.search(grown, "parcel label", hybrid.Meaning(encoder, store), root="all", notice=said.append)

    assert "ship-labels" in titles(hits)
    assert said == []


def test_a_corpus_with_no_vector_at_all_is_ranked_by_words(shop: TextIndex, store: VectorStore):
    encoder = WordCountEncoder()
    said: list[str] = []

    hits = hybrid.search(shop, "parcel", hybrid.Meaning(encoder, store), notice=said.append)

    assert hits == shop.search("parcel")
    assert encoder.asked == []
    assert len(said) == 1
