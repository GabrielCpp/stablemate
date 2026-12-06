"""`ostler.book.decisioncover`: the inputs a todo screen decides on that its phases and lists never read."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from ostler.book.decisioncover import Reads, gap_lines, gaps, screen_reads
from ostler.book.phases import Condition, Phase
from ostler.book.screen import Screen

pytest.importorskip("tree_sitter_language_pack")

SOURCE = """<script lang="ts">
  import { isFeatureOn } from './flags';
  export let todo;
  const pinned = isFeatureOn('pinning') && todo.done;
  const label = isFeatureOn('labels') ? todo.title : todo.id;
</script>
{#if pinned}<p>pinned</p>{/if}
<span>{label}</span>
"""

PINNING = SimpleNamespace(key="pinning")


class Todo:
    def __init__(self) -> None:
        self.done = False
        self.title = "milk"
        self.flag = lambda flag, by: "on"


class Board(Screen):
    source = ("ui/Board.svelte",)
    phases = (Phase("pinned", when=Condition("a done todo is pinned", lambda m, by: m.flag(PINNING, by) == "on" and m.done)),)


def service(tmp_path: Path) -> SimpleNamespace:
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui/Board.svelte").write_text(SOURCE)
    axes = SimpleNamespace(today=date(2026, 1, 1), scenes=(SimpleNamespace(arrange=lambda model: model),))
    app = SimpleNamespace(flag_readers=("isFeatureOn",), ignore=())
    return SimpleNamespace(screens=(Board,), matrices=(axes,), new_model=lambda today: Todo(), app=app)


def test_a_phase_condition_is_traced_to_the_flag_and_the_field_it_reads():
    reads = screen_reads(Board, [Todo()])
    assert reads.flags == {"pinning"}
    assert "done" in reads.fields


def test_a_field_is_covered_by_its_normalized_last_segment():
    reads = Reads(fields={"dueitems"})
    assert reads.covers("field:todo.due_items")
    assert not reads.covers("field:todo.title")


def test_a_membership_is_covered_when_each_part_is():
    reads = Reads(flags={"a"}, fields={"kind"})
    assert reads.covers("class:todo.kind in SHARED")
    assert reads.covers("member:flag:a in field:t.kind")
    assert not reads.covers("member:flag:b in field:t.kind")


def test_the_gaps_are_the_inputs_no_traced_condition_reads(tmp_path):
    found = gaps(service(tmp_path), str(tmp_path))
    assert {g.input for g in found} == {"flag:labels"}
    assert all(g.screen == "Board" and g.path == "ui/Board.svelte" for g in found)


def test_the_finding_names_each_gap_with_its_line(tmp_path):
    lines = gap_lines(gaps(service(tmp_path), str(tmp_path)))
    assert lines[0].endswith("## Inputs a screen decides on that the book does not model")
    assert any("Board: flag:labels at ui/Board.svelte:5" in line for line in lines)
    assert gap_lines([]) == []
