"""A dispatch item named by its caller: the run it starts, and the names groom refuses."""
from __future__ import annotations

from pathlib import Path

import pytest
from _dispatch_queue_support import Configure, FakeProc, launching, status_of, wait_for

from groom import dispatch, dispatch_ledger, dispatch_refusals


def test_a_chosen_run_id_names_the_item_and_the_run_it_launches(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    calls = launching(monkeypatch, [FakeProc()])
    item = dispatch.enqueue("q", {}, str(tmp_path), "coder-S-12")
    assert (item["item_id"], item["run_id"]) == ("coder-S-12", "coder-S-12")
    assert calls == ["coder-S-12"]
    assert status_of("coder-S-12") == dispatch_ledger.DISPATCH_RUNNING


@pytest.mark.parametrize("run_id", ["../x", "a/b", "-lead", "two..dots", "end.", "a" * 65, "sp ace"])
def test_enqueue_refuses_a_run_id_no_directory_or_branch_can_carry(
    dispatching: Configure, tmp_path: Path, run_id: str
):
    dispatching("q")
    with pytest.raises(dispatch_refusals.InvalidRunId):
        dispatch.enqueue("q", {}, str(tmp_path), run_id)
    assert dispatch_ledger.dispatch_list("q") == []


def test_enqueue_refuses_a_run_id_a_live_item_holds_and_reuses_an_ended_one(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    first = FakeProc(pid=1, code=1)
    launching(monkeypatch, [first, FakeProc(pid=2)])
    dispatch.enqueue("q", {"plan": "a"}, str(tmp_path), "coder-S-12")
    with pytest.raises(dispatch_refusals.RunIdTaken):
        dispatch.enqueue("q", {"plan": "b"}, str(tmp_path), "coder-S-12")
    first.done.set()
    wait_for(lambda: status_of("coder-S-12") == dispatch_ledger.DISPATCH_FAILED, "the first run to end")

    again = dispatch.enqueue("q", {"plan": "b"}, str(tmp_path), "coder-S-12")

    assert again["params"] == {"plan": "b"}
    assert (again["status"], again["exit_code"], again["ended_at"]) == (dispatch_ledger.DISPATCH_RUNNING, None, None)
    assert [row["item_id"] for row in dispatch_ledger.dispatch_list("q")] == ["coder-S-12"]
