"""`ostler.book.decisionpass`: the decisions a todo screen takes and the inputs each one reads."""

from __future__ import annotations

from pathlib import Path

import pytest
from ostler.book.decisionpass import Decision, decisions

pytest.importorskip("tree_sitter_language_pack")

LIST = """<script lang="ts">
  import { isFeatureOn } from './flags';
  import Row from './Row.svelte';
  export let todo;
  let items = [];
  const SHARED = ['owner', 'guest'];
  const pinned = isFeatureOn('pinning') && todo.done;
  $: shown = items.filter((i) => i.open);
  fetch('/api/todos').then((r) => r.json()).then((d) => (items = d));
  function archive() {
    if (SHARED.includes(todo.kind)) {
      fetch('/api/archive', { method: 'POST', body: JSON.stringify({ id: todo.id }) });
    }
  }
</script>
{#if pinned}
  <p class={todo.done ? 'a' : 'b'}>pinned</p>
{:else if shown.length}
  <Row {todo} item={items[0]} />
{/if}
<button on:click={archive}>archive</button>
"""

ROW = """<script lang="ts">
  import { isFeatureOn } from './flags';
  export let todo;
  export let item;
  const label = isFeatureOn('labels') && item.open && todo.done ? item.name : todo.title;
  const unused = todo.a ? 1 : 2;
</script>
<span>{label}</span>
"""


@pytest.fixture
def app(tmp_path: Path) -> str:
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui/TodoList.svelte").write_text(LIST)
    (tmp_path / "ui/Row.svelte").write_text(ROW)
    return str(tmp_path)


def _found(app: str, **kwargs) -> dict[int, tuple[str, ...]]:
    found = decisions(app, ["ui/TodoList.svelte", "ui/Row.svelte"], readers=("isFeatureOn",), **kwargs)
    return {d.line: d.inputs for d in found if d.path == "ui/TodoList.svelte"}


def test_a_const_that_the_markup_shows_lists_its_flag_and_its_record_field(app):
    assert _found(app)[7] == ("field:todo.done", "flag:pinning")


def test_an_if_block_reaches_its_inputs_through_the_const_it_reads(app):
    assert _found(app)[16] == ("field:todo.done", "flag:pinning")


def test_a_ternary_in_an_attribute_lists_the_record_field(app):
    assert _found(app)[17] == ("field:todo.done",)


def test_a_filter_over_a_fetched_list_lists_the_answer_of_the_request(app):
    assert _found(app)[8] == ("answer:GET /api/todos",)
    assert _found(app)[18] == ("answer:GET /api/todos",)


def test_a_membership_in_a_constant_list_is_a_class_input_of_the_field(app):
    assert _found(app)[11] == ("class:todo.kind in SHARED", "field:todo.kind")


def test_an_answer_the_screen_does_not_send_is_dropped(app):
    assert 8 not in _found(app, requests=(("GET", "/api/other"),))


def test_a_prop_resolves_to_the_expression_the_parent_passes(app):
    found = decisions(app, ["ui/TodoList.svelte", "ui/Row.svelte"], readers=("isFeatureOn",))
    row = {d.line: d.inputs for d in found if d.path == "ui/Row.svelte"}
    assert row[5] == ("answer:GET /api/todos", "field:todo.done", "flag:labels")


def test_a_branch_that_never_reaches_the_markup_or_a_request_is_not_a_decision(app):
    found = decisions(app, ["ui/Row.svelte"], readers=("isFeatureOn",))
    assert all(d.line != 6 for d in found)


def test_a_decision_in_a_plain_file_that_no_markup_or_request_reads_is_not_listed(tmp_path):
    (tmp_path / "rules.ts").write_text("export const visible = (user) => (isFeatureOn('beta') ? user.admin : false);\n")
    assert decisions(str(tmp_path), ["rules.ts"], readers=("isFeatureOn",)) == []


def test_the_decision_is_ordered_by_path_and_line(app):
    found = decisions(app, ["ui/TodoList.svelte"], readers=("isFeatureOn",))
    assert found == sorted(found, key=lambda d: (d.path, d.line, d.inputs))
    assert all(isinstance(d, Decision) for d in found)
