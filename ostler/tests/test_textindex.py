from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ostler import index, textanswers, textindex, textrows
from ostler.cli import main
from ostler.model import load

from conftest import spec_dir, write


@pytest.fixture
def index_home(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config/config.toml"))
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path / "cache"))
    resolved = tmp_path / "resolved-index"
    monkeypatch.setenv(index.INDEX_DIR_ENV, str(resolved))
    return resolved


NOTES_KIND = """
notes:
  kinds:
    - name: note
      doc_root: notes
      default_path: docs/notes
      path_template: "{name}.md"
"""


def notes(repo: Path) -> Path:
    write(repo / ".agents/templates.yml", NOTES_KIND)
    return repo / "docs" / "notes"


def _concept(slug: str, title: str, body: str) -> str:
    return f"---\ntype: concept\nslug: {slug}\ntitle: {title}\n---\n\n# {title}\n\n{body}\n"


def _search(repo: Path, q: str, **kw) -> list[dict]:
    with index.session(repo, enabled=False):
        return textanswers.search(load(repo), q, **kw)


def _refresh(repo: Path, store: index.IndexStore | None) -> textindex.RefreshReport:
    graph = load(repo)
    ti = textindex.TextIndex.open(store, graph)
    try:
        return ti.refresh(graph)
    finally:
        ti.close()


def test_rows_for_gives_preamble_and_section_rows(repo: Path):
    page = repo / "docs/specs/area/guide.md"
    write(page, "---\ntype: concept\nslug: guide\ntitle: Guide\n---\n\nLead words.\n\n"
                "# Guide\n\n## Setup\n\n### Install\n\nrun the installer\n\n- a bullet here\n")
    rows = textrows.rows_for("services", page, load(repo))
    assert [(r.anchor, r.heading) for r in rows] == [
        ("", ""), ("install", "Guide > Setup > Install")]
    assert rows[0].body == "Lead words."
    assert "run the installer" in rows[1].body
    assert "a bullet here" in rows[1].body
    assert rows[1].node == "docs/specs/area/guide"
    assert rows[1].path == "docs/specs/area/guide.md"
    assert rows[1].type == "concept"
    assert rows[1].slug == "guide"
    assert rows[1].title == "Guide"


def test_title_match_outranks_body_match(repo: Path):
    write(notes(repo) / "area/a.md", _concept("a", "Zebra crossing", "nothing relevant"))
    write(notes(repo) / "area/b.md", _concept("b", "Other", "a zebra appears here"))
    for name in ("c", "d", "e"):
        write(notes(repo) / f"area/{name}.md", _concept(name, name.upper(), "a horse"))
    hits = _search(repo, "zebra")
    assert [h["path"] for h in hits][:2] == ["docs/notes/area/a.md", "docs/notes/area/b.md"]
    assert hits[0]["score"] > hits[1]["score"]


def test_porter_stemming_finds_parallel(repo: Path):
    write(notes(repo) / "area/p.md", _concept("p", "Speed", "uses parallelism widely"))
    hits = _search(repo, "parallel")
    assert any(h["path"] == "docs/notes/area/p.md" for h in hits)


def _element(name: str, body: str) -> textrows.Row:
    return textrows.Row(root=textrows.BOOKS, type="action", node=f"shop:{name}", path=f"shop:{name}", anchor="",
                        heading="", title=name, slug=name, body=body, source="book:shop")


def test_a_word_inside_a_camel_case_name_finds_the_element():
    rows = [_element("RefundOrder", "gives the money back"), _element("CancelSubscription", "ends the plan"),
            _element("HTTPGateway", "carries each call")]
    assert [h["title"] for h in textindex.search_rows(rows, "order")] == ["RefundOrder"]
    assert [h["title"] for h in textindex.search_rows(rows, "subscription")] == ["CancelSubscription"]
    assert [h["title"] for h in textindex.search_rows(rows, "gateway")] == ["HTTPGateway"]
    assert [h["title"] for h in textindex.search_rows(rows, "refund order")] == ["RefundOrder"]


def test_a_name_word_outranks_a_body_mention():
    rows = [_element("Checkout", "the order is placed and the order is paid"), _element("RefundOrder", "gives the money back")]
    assert [h["title"] for h in textindex.search_rows(rows, "order")] == ["RefundOrder", "Checkout"]


def test_a_camel_case_title_of_a_page_is_found_by_its_words(repo: Path):
    write(notes(repo) / "area/n.md", _concept("n", "ZebraLedger", "counts the stripes"))
    assert [h["path"] for h in _search(repo, "ledger")] == ["docs/notes/area/n.md"]


def test_a_damaged_index_is_thrown_away_and_read_again(repo: Path, index_home: Path):
    write(notes(repo) / "area/n.md", _concept("n", "ZebraLedger", "counts the stripes"))
    with index.session(repo, directory=index_home):
        textanswers.search(load(repo), "ledger")
        kept = next((index_home / "textindex").glob("*.sqlite"))
        kept.write_bytes(b"not a database" * 400)
        assert [h["path"] for h in textanswers.search(load(repo), "ledger")] == ["docs/notes/area/n.md"]


def test_a_plan_indexed_later_moves_no_score_of_a_page(repo: Path, index_home: Path):
    write(notes(repo) / "area/n.md", _concept("n", "Zebra", "counts the stripes"))
    write(spec_dir("STORY-1") / "plan.md", "---\ntype: spec.plan\n---\n\n# Plan\n\nThe zebra plan.\n")
    with index.session(repo, directory=index_home):
        before = textanswers.search(load(repo), "zebra")
        assert textanswers.search(load(repo), "zebra", root="specs")
        assert textanswers.search(load(repo), "zebra") == before


def test_refresh_is_incremental(repo: Path, index_home: Path):
    write(notes(repo) / "area/rec.md", _concept("rec", "Rec", "first text"))
    write(notes(repo) / "area/rec2.md", _concept("rec2", "Rec 2", "second text"))
    store = index.IndexStore(repo, directory=index_home)
    first = _refresh(repo, store)
    assert first.indexed == first.files > 0
    assert _refresh(repo, store).indexed == 0
    write(notes(repo) / "area/rec.md", _concept("rec", "Rec", "changed text"))
    assert _refresh(repo, store).indexed == 1
    (notes(repo) / "area/rec2.md").unlink()
    report = _refresh(repo, store)
    assert (report.indexed, report.removed) == (0, 1)
    graph = load(repo)
    ti = textindex.TextIndex.open(store, graph)
    try:
        assert not [h for h in ti.search("rec2") if h["path"].endswith("rec2.md")]
    finally:
        ti.close()


def test_second_refresh_reads_no_file(repo: Path, index_home: Path, monkeypatch):
    store = index.IndexStore(repo, directory=index_home)
    _refresh(repo, store)
    reads: list[Path] = []
    original = Path.read_bytes

    def counting(self: Path) -> bytes:
        reads.append(self)
        return original(self)

    graph = load(repo)
    ti = textindex.TextIndex.open(store, graph)
    try:
        monkeypatch.setattr(Path, "read_bytes", counting)
        assert ti.refresh(graph).indexed == 0
    finally:
        ti.close()
    assert reads == []


def test_touch_without_change_reindexes_nothing(repo: Path, index_home: Path):
    page = notes(repo) / "area/rec.md"
    write(page, _concept("rec", "Rec", "some text"))
    store = index.IndexStore(repo, directory=index_home)
    _refresh(repo, store)
    page.write_bytes(page.read_bytes())
    os.utime(page, ns=(1, 1))
    assert _refresh(repo, store).indexed == 0


def test_epoch_change_drops_rows(repo: Path, index_home: Path):
    store = index.IndexStore(repo, directory=index_home)
    first = _refresh(repo, store)
    assert _refresh(repo, store).indexed == 0
    store._epoch = "another-epoch"
    assert _refresh(repo, store).indexed == first.files


def test_a_scenario_checkout_under_a_spec_is_not_searched(repo: Path):
    spec = spec_dir("STORY-1")
    write(spec / "plan.md", "---\ntype: spec.plan\n---\n\n# Plan\n\nThe zebra ledger plan.\n")
    write(spec / "qa/scenario/AGENTS.md", "# Agents\n\nThe zebra ledger rules.\n")
    write(spec / "qa/scenario/docs/specs/copy.md", _concept("copy", "Copy", "A zebra ledger page."))
    paths = [hit["path"] for hit in _search(repo, "zebra ledger", root="specs")]
    assert len(paths) == 1
    assert paths[0].endswith("STORY-1/spec/plan.md")


def test_a_refresh_drops_the_rows_of_a_copy_below_a_spec(repo: Path, index_home: Path):
    spec = spec_dir("STORY-1")
    plan = spec / "plan.md"
    write(plan, "---\ntype: spec.plan\n---\n\n# Plan\n\nThe zebra ledger plan.\n")
    store = index.IndexStore(repo, directory=index_home)
    _refresh(repo, store)
    moved = spec / "qa/scenario/plan.md"
    moved.parent.mkdir(parents=True)
    plan.rename(moved)
    assert _refresh(repo, store).removed == 1
    ti = textindex.TextIndex.open(store, load(repo))
    try:
        assert not ti.search("zebra")
    finally:
        ti.close()


def test_type_and_root_filters(repo: Path):
    write(notes(repo) / "area/c.md", _concept("c", "Gizmo", "gizmo concept"))
    write(notes(repo) / "area/f.md",
          "---\ntype: flow\nslug: f\ntitle: Gizmo flow\n---\n\n# Gizmo flow\n\ngizmo steps\n")
    both = {h["type"] for h in _search(repo, "gizmo")}
    assert {"concept", "flow"} <= both
    assert {h["type"] for h in _search(repo, "gizmo", etype="flow")} == {"flow"}
    assert _search(repo, "gizmo", root="epics") == []
    assert {h["root"] for h in _search(repo, "gizmo", root="notes")} == {"notes"}


def test_default_search_leaves_out_plans_and_history(repo: Path):
    write(notes(repo) / "demo/concepts/okapi.md", _concept("okapi", "Okapi", "okapi today"))
    spec = spec_dir("STORY-1")
    write(spec / "plan.md", "---\ntype: spec.plan\n---\n\n# Plan\n\nThe okapi plan.\n")
    assert {h["root"] for h in _search(repo, "okapi")} == {"notes"}
    assert {h["root"] for h in _search(repo, "okapi", root="specs")} == {"specs"}
    assert {h["root"] for h in _search(repo, "okapi", root="all")} == {"notes", "specs"}
    assert {h["root"] for h in _search(repo, "okapi", etype="spec.plan")} == {"specs"}


def test_one_page_cannot_fill_the_hits(repo: Path):
    sections = "".join(f"## Part {n}\n\nokapi okapi okapi\n\n" for n in range(5))
    write(notes(repo) / "demo/concepts/many.md", _concept("many", "Okapi many", sections))
    write(notes(repo) / "demo/concepts/one.md", _concept("one", "One", "an okapi once"))
    paths = [h["path"] for h in _search(repo, "okapi", limit=3)]
    assert len(paths) == 3
    assert sum(path.endswith("many.md") for path in paths) == 2
    assert paths[-1].endswith("one.md")


def test_disabled_index_searches_without_a_file(repo: Path, index_home: Path):
    with index.session(repo, directory=index_home, enabled=False):
        hits = textanswers.search(load(repo), "thing works", root="all")
    assert hits
    assert not (index_home / "textindex").exists()


def test_enabled_index_writes_one_file(repo: Path, index_home: Path):
    with index.session(repo, directory=index_home):
        textanswers.search(load(repo), "thing works")
    assert len(list((index_home / "textindex").glob("*.sqlite"))) == 1


def test_cli_search_json(repo: Path, index_home: Path, capsys):
    assert main(["-C", str(repo), "search", "thing works", "--root", "epics", "--json"]) == 0
    hits = json.loads(capsys.readouterr().out)
    assert hits
    assert set(hits[0]) == {
        "root", "type", "node", "path", "anchor", "heading", "title", "score", "snippet"}


def test_cli_search_human(repo: Path, index_home: Path, capsys):
    assert main(["-C", str(repo), "search", "thing works", "--root", "epics"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].split()[1].startswith("epics/")
    assert out[1].startswith("        ")


def test_cli_index_build_json(repo: Path, index_home: Path, capsys):
    assert main(["-C", str(repo), "index", "build", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert set(report) == {"files", "sections", "indexed", "removed", "dir"}
    assert report["indexed"] == report["files"] > 0


def test_cli_match_rejects_bad_syntax(repo: Path, index_home: Path, capsys):
    assert main(["-C", str(repo), "search", '"unterminated', "--match"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: could not search:")


def test_no_document_root_is_named_adrs(repo: Path):
    assert "adrs" not in load(repo).doc_roots
    assert "decisions" not in load(repo).doc_roots


_LONG_BODY = " ".join(f"filler{n}" for n in range(80)) + " zebra tail-marker"


def test_full_gives_each_hit_its_whole_section_and_a_plain_search_none(repo: Path, index_home: Path, capsys):
    write(notes(repo) / "area/a.md", _concept("a", "Zebra crossing", _LONG_BODY))
    assert main(["-C", str(repo), "search", "zebra", "--root", "all", "--json"]) == 0
    plain = json.loads(capsys.readouterr().out)
    assert plain and all("body" not in hit for hit in plain)
    assert main(["-C", str(repo), "search", "zebra", "--root", "all", "--full", "--json"]) == 0
    full = json.loads(capsys.readouterr().out)
    assert [hit["body"].endswith("tail-marker") for hit in full if hit["path"] == "docs/notes/area/a.md"] == [True]


def test_full_gives_the_same_body_without_the_index(repo: Path):
    write(notes(repo) / "area/a.md", _concept("a", "Zebra crossing", _LONG_BODY))
    hits = _search(repo, "zebra", full=True)
    assert any(hit["body"].endswith("tail-marker") for hit in hits)
