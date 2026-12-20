from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from okf_book.catch_up.flows import UPDATE, advance, book_exits, build_flow, stale_book, walk

from okf_book.support import Reply
from workhorse_workflows.kit.qa.runner import copy_lease
from workhorse_workflows.okf_book.shared import book_stack

DONE: dict[str, Reply] = {UPDATE: lambda _args: {"done": "the ledger book", "blocked": "", "added": []}}


def test_a_catch_up_plays_on_a_copy_named_by_its_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack_leases: list[tuple[str, str]]) -> None:
    seen_leases: list[str] = []

    def capture(_args: object) -> dict[str, object]:
        seen_leases.append(os.environ.get("STABLEMATE_LEASE", ""))
        return {"done": "the ledger book", "blocked": "", "added": []}

    flow, _runner, seen = stale_book(tmp_path, monkeypatch, {UPDATE: capture})
    stack_file = flow.root / "services" / "stack" / "stack.yml"
    stack_file.parent.mkdir(parents=True, exist_ok=True)
    stack_file.write_text("services:\n  ledger:\n    about: ledger\n", encoding="utf-8")
    (stack_file.parent / "services").mkdir(parents=True, exist_ok=True)
    (stack_file.parent / "services" / "ledger.yml.j2").write_text("image: alpine:3.20\n", encoding="utf-8")
    monkeypatch.setattr(book_stack, "stack_near", Mock(return_value=str(flow.root / "services")))

    flow.start()
    step = walk(flow, flow.books(), "write")
    step = advance(flow, step)
    walk(flow, step, "stamp")

    run = next(argv for argv in seen if argv[3:5] == ["run", "services.ledger"])
    assert flow.stack_copy == copy_lease(flow.run_id)
    assert seen_leases == [flow.stack_copy]
    assert run[run.index("--copy") + 1] == flow.stack_copy
    assert stack_leases == [("up", flow.stack_copy)]


def test_a_catch_up_tears_its_copy_down_at_the_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack_leases: list[tuple[str, str]]) -> None:
    book_exits(monkeypatch)
    flow, _runner, _env = build_flow(tmp_path)

    flow.summarize()

    assert stack_leases == [("down", flow.stack_copy)]


def test_a_catch_up_of_a_book_with_no_stack_leases_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack_leases: list[tuple[str, str]]) -> None:
    book_exits(monkeypatch)
    flow, _runner, _env = build_flow(tmp_path)
    monkeypatch.setattr(book_stack, "stack_near", Mock(return_value=""))

    flow.start()
    flow.summarize()

    assert flow.stack_copy == ""
    assert stack_leases == []
