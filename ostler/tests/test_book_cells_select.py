"""`ostler book cells`: the combinations of the inputs a change touched, mapped to the scenes of a todo book."""

from __future__ import annotations

import argparse
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book.cellselect import cmd_cells, cells_to_play, select, wanted_scenes
from ostler.book.cli import build_parser
from ostler.book.screen import Screen
from ostler.book.wanted import request

pytest.importorskip("tree_sitter_language_pack")

SOURCE = """<script lang="ts">
  export let todo;
  import { isFeatureOn } from '../flags';
  const pinned = isFeatureOn('pinning') && todo.done;
  const label = isFeatureOn('labels') ? todo.title : todo.id;
  export let compact = false;
</script>
{#if pinned}<p>pinned</p>{/if}
<span>{label}</span>
"""


LIST = """<script lang="ts">
  let items = [];
  fetch('/api/todos').then((r) => r.json()).then((d) => (items = d));
  $: shown = items.filter((i) => i.open);
</script>
{#if shown.length}<p>some</p>{/if}
"""


class Answer:
    def __init__(self, status: int = 200, body: str = "") -> None:
        self.status, self.body = status, body


class Todo:
    def __init__(self) -> None:
        self.done = False
        self.title = "milk"
        self.on: set[str] = set()
        self.lists: dict[tuple[str, str], Answer] = {}

    def flag(self, flag: Any, by: Any) -> str:
        return "on" if flag.key in self.on else "off"

    def page_answer(self, request: Any) -> Answer | None:
        return self.lists.get((request.method, request.path))


def scene(name: str, **given: Any) -> SimpleNamespace:
    def arrange(model: Todo) -> Todo:
        model.on = set(given.get("on", ()))
        model.done = given.get("done", False)
        if "list" in given:
            model.lists[("GET", "/api/todos")] = given["list"]
        return model

    return SimpleNamespace(name=name, arrange=arrange)


class Board(Screen):
    source = ("ui/Board.svelte",)


class Rows(Screen):
    source = ("ui/List.svelte",)
    sends = (request("GET", "/api/todos"),)


def _git(folder: Path, *arguments: str) -> None:
    subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            *arguments,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def app(tmp_path: Path) -> Path:
    root = tmp_path / "todo-app"
    (root / "ui").mkdir(parents=True)
    (root / "ui/Board.svelte").write_text(SOURCE)
    _git(tmp_path, "init", "--quiet", str(root))
    _git(root, "add", ".")
    _git(root, "commit", "--quiet", "-m", "init")
    return root


def head(app: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(app), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def edit(app: Path, old: str, new: str) -> None:
    path = app / "ui/Board.svelte"
    path.write_text(path.read_text().replace(old, new))


def service() -> SimpleNamespace:
    scenes = (
        scene("plain"),
        scene("tagged", on={"labels"}),
        scene("pinned", on={"pinning"}),
        scene("finished", done=True),
    )
    axes = SimpleNamespace(record="Todo", today=date(2026, 1, 1), scenes=scenes)
    book = SimpleNamespace(flag_readers=("isFeatureOn",), ignore=(), roots=("ui",))
    return SimpleNamespace(
        screens=(Board,),
        matrices=(axes,),
        new_model=lambda today: Todo(),
        app=book,
        documentation=None,
        name="todo",
    )


def run(app: Path, since: str, cap: int = 32) -> argparse.Namespace:
    return argparse.Namespace(
        app=str(app), since=since, story=None, cap_cells=cap, service="todo"
    )


def test_every_combination_of_a_decision_within_the_cap_is_selected():
    found = select([("flag:a", "flag:b"), ("flag:c",)], 32)
    both = {tuple(sorted(dict(c).items())) for c in found}
    assert len(found) == 4 + 2
    assert (("flag:a", "on"), ("flag:b", "off")) in both
    assert (("flag:c", "off"),) in both


def test_a_decision_over_the_cap_is_covered_pairwise_not_in_full():
    inputs = tuple(f"flag:f{i}" for i in range(8))
    found = select([inputs], 32)
    assert 0 < len(found) < 2**8
    pairs = {(a, va, b, vb) for c in found for (a, va) in c for (b, vb) in c if a < b}
    assert len(pairs) == 28 * 4


def test_a_selection_is_the_same_every_time():
    inputs = tuple(f"answer:GET /p{i}" for i in range(4))
    assert select([inputs], 32) == select([inputs], 32)


def test_only_the_decision_the_change_touches_is_selected(app, capsys):
    base = head(app)
    edit(app, "isFeatureOn('labels')", "isFeatureOn('tags')")
    assert cmd_cells(service(), run(app, base)) == 0
    out = capsys.readouterr().out
    assert "flag:tags=on" in out
    assert "flag:pinning" not in out


def test_a_combination_maps_to_the_scenes_whose_state_gives_each_input(app, capsys):
    base = head(app)
    edit(
        app,
        "isFeatureOn('pinning') && todo.done",
        "isFeatureOn('pinning') && todo.done === true",
    )
    cmd_cells(service(), run(app, base))
    out = capsys.readouterr().out
    cells = out.split("## Combinations no scene reaches")[0]
    assert "- Todo:plain <- field:todo.done=unset, flag:pinning=off" in cells
    assert "- Todo:pinned <- field:todo.done=unset, flag:pinning=on" in cells
    assert "- Todo:finished <- field:todo.done=set, flag:pinning=off" in cells


def test_a_combination_no_scene_gives_is_listed_apart(app, capsys):
    base = head(app)
    edit(
        app,
        "isFeatureOn('pinning') && todo.done",
        "isFeatureOn('pinning') && todo.done === true",
    )
    cmd_cells(service(), run(app, base))
    unreached = capsys.readouterr().out.split("## Combinations no scene reaches")[1]
    assert "field:todo.done=set, flag:pinning=on" in unreached
    assert "ui/Board.svelte" in unreached


def test_a_page_answer_input_is_read_from_what_the_scene_told_the_page(app, capsys):
    (app / "ui/List.svelte").write_text(LIST)
    _git(app, "add", ".")
    _git(app, "commit", "--quiet", "-m", "list")
    base = head(app)
    (app / "ui/List.svelte").write_text(LIST.replace("i.open", "i.done"))
    scenes = (
        scene("plain"),
        scene("failing", list=Answer(500)),
        scene("empty", list=Answer(200, "[]")),
    )
    shown = service()
    shown.screens = (Rows,)
    shown.matrices[0].scenes = scenes
    cmd_cells(shown, run(app, base))
    out = capsys.readouterr().out
    assert "- Todo:plain <- answer:GET /api/todos=ok" in out
    assert "- Todo:failing <- answer:GET /api/todos=error" in out
    assert "- Todo:empty <- answer:GET /api/todos=empty" in out


def test_nothing_changed_selects_nothing(app, capsys):
    assert cmd_cells(service(), run(app, head(app))) == 0
    assert "no decision of a screen overlaps the change" in capsys.readouterr().out


def test_the_cells_of_a_printed_file_name_the_scenes_to_play(tmp_path):
    listing = tmp_path / "cells.md"
    listing.write_text(
        "## Cells to play\n- Todo:plain <- flag:pinning=off\n- Todo:plain <- flag:labels=off\n"
        "- Todo:tagged <- flag:labels=on\n\n## Combinations no scene reaches\n- flag:x=on (Board ui/Board.svelte:4)\n"
    )
    assert wanted_scenes(str(listing)) == frozenset({"Todo:plain", "Todo:tagged"})


def test_only_the_scenes_of_the_file_are_played():
    keep = cells_to_play(frozenset({"Todo:tagged"}))
    axes = SimpleNamespace(record="Todo")
    assert keep(axes, SimpleNamespace(name="tagged"), "toggle")
    assert not keep(axes, SimpleNamespace(name="plain"), "toggle")


def test_the_run_command_takes_a_file_of_cells():
    parsed = build_parser().parse_args(["run", "services.todo", "--cells", "cells.md"])
    assert parsed.cells == "cells.md"
    chosen = build_parser().parse_args(
        ["cells", "services.todo", "--app", "/a", "--since", "abc", "--cap-cells", "8"]
    )
    assert (chosen.since, chosen.cap_cells, chosen.story) == ("abc", 8, None)


def test_a_decision_that_reads_a_changed_definition_is_touched(app, capsys):
    base = head(app)
    edit(app, "isFeatureOn('pinning')", "isFeatureOn('pins')")
    cmd_cells(service(), run(app, base))
    out = capsys.readouterr().out
    assert "ui/Board.svelte:4" in out
    assert "ui/Board.svelte:8" in out
