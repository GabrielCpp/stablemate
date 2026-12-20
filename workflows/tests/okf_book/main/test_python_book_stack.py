"""Per-run stack leasing and scoped lease env for WritePythonBook / upgrade-python-book."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from okf_book.main.flows import book_exits, build_flow, written_book
from workhorse.pyflow import Done

from workhorse_workflows.kit.qa.runner import copy_lease

WRITE = "write-python-book"


def test_write_python_book_leases_copy_propagates_env_and_releases_on_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack_leases: list[tuple[str, str]]
) -> None:
    seen_leases: list[str] = []

    def capture(_args: object) -> dict[str, object]:
        seen_leases.append(os.environ.get("STABLEMATE_LEASE", ""))
        return {"done": "the ledger book", "blocked": ""}

    flow, _runner = build_flow(tmp_path, {WRITE: capture})
    written_book(flow)
    stack_file = flow.root / "services" / "stack" / "stack.yml"
    stack_file.parent.mkdir(parents=True, exist_ok=True)
    stack_file.write_text("services:\n  ledger:\n    about: ledger\n", encoding="utf-8")
    (stack_file.parent / "services").mkdir(parents=True, exist_ok=True)
    (stack_file.parent / "services" / "ledger.yml.j2").write_text("image: alpine:3.20\n", encoding="utf-8")
    seen = book_exits(monkeypatch)

    flow.start()
    assert flow.stack_copy == copy_lease(flow.run_id)
    assert stack_leases == [("up", flow.stack_copy)]

    flow.write(gate="", lap=1)
    assert seen_leases == [flow.stack_copy]

    flow.play(lap=1)
    run = next(argv for argv in seen if argv[3:5] == ["run", "services.ledger"])
    assert run[run.index("--copy") + 1] == flow.stack_copy

    done = flow.commit(lap=1)
    assert isinstance(done, Done)
    assert stack_leases == [("up", flow.stack_copy), ("down", flow.stack_copy)]
