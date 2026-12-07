"""Typed parameter validation, external workflow registration, and force-killed stop state in groom dispatch."""
from __future__ import annotations

import sys
from pathlib import Path

import _catalog_support as cat
import pytest
from _dispatch_queue_support import Configure, enqueue_one

from groom import dispatch, dispatch_ledger, dispatch_refusals, store


def test_a_stopped_item_reads_interrupted_after_a_restart_lost_its_telemetry(dispatching: Configure):
    dispatching("q")
    dispatch_ledger.dispatch_enqueue("s", queue="q", command="c")
    dispatch_ledger.dispatch_start("s", run_id="s", pid=1)
    dispatch_ledger.dispatch_finish("s", status=dispatch_ledger.DISPATCH_FAILED, exit_code=130)

    states = {row["item_id"]: row["state"] for row in dispatch.items("q")}

    assert states == {"s": "interrupted"}


def test_a_force_killed_stopped_item_still_reads_interrupted(dispatching: Configure):
    dispatching("q")
    dispatch_ledger.dispatch_enqueue("k", queue="q", command="c")
    dispatch_ledger.dispatch_start("k", run_id="k", pid=1)
    dispatch_ledger.dispatch_mark_stop_requested("k")
    dispatch_ledger.dispatch_finish("k", status=dispatch_ledger.DISPATCH_FAILED, exit_code=-9)

    states = {row["item_id"]: row["state"] for row in dispatch.items("q")}

    assert states == {"k": "interrupted"}


def test_enqueue_refuses_invalid_enum_and_boolean_types(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching()
    cat.install(
        monkeypatch,
        cat.entry(
            "coder",
            cat.param("mode", "select", choices=["all", "epic", "story"], default="all"),
            cat.param("worktree", "boolean", default=True),
        ),
    )
    with pytest.raises(dispatch_refusals.InvalidParams) as bad_choice:
        enqueue_one("coder", tmp_path, {"mode": "invalid"})
    assert bad_choice.value.invalid == {"mode": "must be one of: all, epic, story"}

    with pytest.raises(dispatch_refusals.InvalidParams) as bad_bool:
        enqueue_one("coder", tmp_path, {"worktree": "yes"})
    assert bad_bool.value.invalid == {"worktree": "must be true or false"}


def test_register_and_remove_external_workflow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setenv("PATH", "")
    store.reset()
    dispatch.reset()
    script = tmp_path / "my-external-flow"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "if sys.argv[1:] == ['catalog']:\n"
        "    print(json.dumps({'workflow': 'ext', 'command': 'my-external-flow', 'flow': 'default', "
        "'params': [{'name': 'mode', 'type': 'select', 'required': False, 'default': 'a', 'choices': ['a', 'b']}, "
        "{'name': 'worktree', 'type': 'boolean', 'required': False, 'default': True}]}))\n"
    )
    script.chmod(0o755)

    try:
        added = dispatch.add_workflow(str(script))
        assert added["workflow"] == "ext"
        assert added["path"] == str(script.resolve())

        rows = {row["name"]: row for row in dispatch.queue_status()}
        assert "ext" in rows
        assert rows["ext"]["registered"] is True
        assert rows["ext"]["command"] == str(script.resolve())

        assert dispatch.remove_workflow("ext") is True
        assert "ext" not in {row["name"] for row in dispatch.queue_status()}
        assert dispatch.remove_workflow("ext") is False
    finally:
        dispatch.reset()
        store.reset()
