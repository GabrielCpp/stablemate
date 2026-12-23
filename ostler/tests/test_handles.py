"""Short handles end to end: the universe they abbreviate within, the render seam, the CLI modes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ostler import ids, register
from ostler.api import Ostler
from ostler.cli import main
from ostler.model import load

pytestmark = pytest.mark.usefixtures("minting_root")


def run(root: Path, *argv: str) -> int:
    return main(["-C", str(root), *argv])


def _repo(tmp_path: Path) -> tuple[Ostler, dict[str, str]]:
    """A repo carrying one of each id-bearing thing, and the ids it minted."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    okf = Ostler(tmp_path)
    epic = okf.create_epic("checkout", "Checkout").entity_id
    seed = okf.allocate_id()
    okf.add_seed("checkout", seed, status="researched", summary="take a payment")
    story = okf.create_story("checkout", "01-pay", "Pay", covers=[seed]).entity_id
    filed = okf.backlog_add("wire the receipt email", repo="acme", area="mail")
    assert filed.ok, filed.message
    item = filed.entity_id
    return okf, {"epic": epic, "seed": seed, "story": story,
                 "backlog": item}



def test_known_collects_ids_from_every_place_they_are_written(tmp_path: Path):
    okf, minted = _repo(tmp_path)
    known = ids.known(okf.reload().graph)
    for kind, identifier in minted.items():
        assert identifier in known, kind
    assert known == sorted(known)


def test_known_is_the_same_set_for_every_command(tmp_path: Path):
    okf, _ = _repo(tmp_path)
    graph = okf.reload().graph
    assert ids.known(graph) == ids.known(okf.reload().graph)



def test_table_agrees_with_abbreviate_for_every_id(tmp_path: Path):
    okf, _ = _repo(tmp_path)
    known = ids.known(okf.graph)
    assert ids.table(known) == {i: ids.abbreviate(i, known) for i in known}


def test_table_leaves_a_legacy_id_whole(tmp_path: Path):
    assert ids.table(["ACME-42", "ACME-" + "0" * 26])["ACME-42"] == "ACME-42"



def test_shorten_rewrites_ids_inside_strings_lists_and_values(tmp_path: Path):
    okf, minted = _repo(tmp_path)
    table = ids.table(ids.known(okf.graph))
    epic = minted["epic"]
    row = {"id": epic, "covers": [minted["seed"]], "text": f"see {epic} for context"}
    out = ids.shorten(row, table)
    assert out["id"] == table[epic]
    assert out["covers"] == [table[minted["seed"]]]
    assert out["text"] == f"see {table[epic]} for context"


def test_shorten_leaves_keys_alone(tmp_path: Path):
    okf, minted = _repo(tmp_path)
    table = ids.table(ids.known(okf.graph))
    assert list(ids.shorten({minted["epic"]: "frozen"}, table)) == [minted["epic"]]


def test_shorten_does_not_touch_things_that_merely_look_id_ish():
    table = {"ACME-" + "0" * 26: "ACME-KKKKKK"}
    for text in ("docs/epics/0001-checkout/stories/01-pay/story.md",
                 "docs/specs/area/rec.md#the-anchor",
                 "a hyphenated-word in prose",
                 "ACME-" + "0" * 25):
        assert ids.shorten(text, table) == text


def test_shorten_leaves_an_id_inside_a_path_whole():
    full = "ACME-" + "0" * 26
    table = {full: "ACME-KKKKKK"}
    for text in (f"/home/u/artifacts/specs/{full}",
                 f"docs/specs/{full}/qa.md",
                 f"{full}/plan.md",
                 f"C:\\artifacts\\specs\\{full}",
                 f"docs/epics/{full}.md"):
        assert ids.shorten(text, table) == text
    assert ids.shorten(f"see {full}.", table) == "see ACME-KKKKKK."


def test_path_spec_prints_the_full_id_even_with_handles(tmp_path: Path, capsys):
    okf, minted = _repo(tmp_path)
    assert run(tmp_path, "path", "spec", minted["story"]) == 0
    assert capsys.readouterr().out.strip().endswith(f"/stories/{minted['story']}/spec")


def test_resolve_expands_a_handle_and_passes_anything_else_through(tmp_path: Path):
    okf, minted = _repo(tmp_path)
    graph = okf.graph
    handle = ids.table(ids.known(graph))[minted["seed"]]
    assert ids.resolve(graph, handle) == minted["seed"]
    assert ids.resolve(graph, minted["seed"]) == minted["seed"]
    assert ids.resolve(graph, "01-pay") == "01-pay"
    assert ids.resolve(graph, "") == ""



def test_human_output_abbreviates_and_json_does_not(tmp_path: Path, capsys):
    okf, minted = _repo(tmp_path)
    handle = ids.table(ids.known(okf.graph))[minted["epic"]]

    assert run(tmp_path, "list", "--type", "epic") == 0
    human = capsys.readouterr().out
    assert handle in human and minted["epic"] not in human

    assert run(tmp_path, "list", "--type", "epic", "--json") == 0
    rows = json.loads(capsys.readouterr().out)
    assert any(r.get("id") == minted["epic"] for r in rows)


def test_the_flags_override_either_default(tmp_path: Path, capsys):
    okf, minted = _repo(tmp_path)
    handle = ids.table(ids.known(okf.graph))[minted["epic"]]

    assert run(tmp_path, "--full-ids", "list", "--type", "epic") == 0
    assert minted["epic"] in capsys.readouterr().out

    assert run(tmp_path, "--handles", "list", "--type", "epic", "--json") == 0
    assert handle in capsys.readouterr().out


def test_a_freshly_minted_id_prints_as_a_handle(tmp_path: Path, capsys):
    (tmp_path / ".git").mkdir()
    capsys.readouterr()
    assert run(tmp_path, "create", "epic", "checkout", "--title", "Checkout") == 0
    printed = capsys.readouterr().out
    minted = Ostler(tmp_path).graph.epics[0].eid
    assert minted not in printed
    assert ids.abbreviate(minted, [minted]) in printed



def test_a_handle_is_accepted_wherever_an_id_is(tmp_path: Path, capsys):
    okf, minted = _repo(tmp_path)
    table = ids.table(ids.known(okf.graph))

    assert run(tmp_path, "query", "stories-covering-seed",
               table[minted["seed"]], "--json") == 0
    assert json.loads(capsys.readouterr().out), "the handle resolved to the seed"

    record = okf.file_record(repo="api-service", area="billing", pattern="p", summary="s",
                             filed_by="qa")
    assert record.record and record.path
    handle = ids.table(ids.known(okf.reload().graph))[record.record.id]
    assert run(tmp_path, "backlog", "prune", handle) == 0
    assert register.Record.read(record.path).status == "done"


def test_a_command_takes_back_the_epic_and_milestone_handles_it_printed(tmp_path: Path, capsys):
    (tmp_path / ".git").mkdir()
    assert run(tmp_path, "create", "epic", "checkout", "--title", "Checkout") == 0
    assert run(tmp_path, "create", "milestone", "first", "--title", "First") == 0
    capsys.readouterr()
    graph = Ostler(tmp_path).graph
    table = ids.table(ids.known(graph))
    epic, milestone = table[graph.epics[0].eid], table[graph.milestones[0].eid]

    assert run(tmp_path, "milestone", "epics", milestone, epic) == 0, capsys.readouterr()
    assert run(tmp_path, "create", "story", epic, "pay", "--title", "Pay") == 0, capsys.readouterr()
    capsys.readouterr()
    assert run(tmp_path, "--full-ids", "path", "epic", epic) == 0
    assert capsys.readouterr().out.strip().endswith(graph.epics[0].eid)

    after = Ostler(tmp_path).graph
    assert after.milestones[0].epic_refs == [after.epics[0].eid]
    assert [story.slug for story in after.epics[0].stories] == ["pay"]


def test_seed_add_by_handle_updates_rather_than_filing_a_second_seed(tmp_path: Path):
    okf, minted = _repo(tmp_path)
    handle = ids.table(ids.known(okf.graph))[minted["seed"]]
    assert run(tmp_path, "seed", "add", "checkout", handle,
               "--status", "resolved", "--summary", "done") == 0
    seeds = load(tmp_path).epics[0].seeds
    assert [s.id for s in seeds] == [minted["seed"]]
    assert seeds[0].status == "resolved"
