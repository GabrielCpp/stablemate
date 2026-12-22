"""A selection that reaches several books writes one plan per book, and each service is handed its own."""
from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest

from workhorse_workflows.coder.qa import nodes
from workhorse_workflows.okf_book.shared import book_gates

JOURNEYS = {"api": "Onboard staff", "web": "Fill in the profile"}


def _affected(argv: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
    """Writes the plan of both books as ostler does, the asked one's lines printed first and long enough that a tail drops them."""
    out = Path(argv[argv.index("--out") + 1])
    out.mkdir(parents=True, exist_ok=True)
    printed: list[str] = []
    for service, journey in JOURNEYS.items():
        written = out / f"{service}-affected.json"
        written.write_text(json.dumps({"plan": "partial", "only": [], "by_journey": [journey]}), encoding="utf-8")
        printed += [f"written: {written}", *["a changed case"] * 500]
    books = [{"service": name, "module": f"services.{name}", "file": f"{name}-affected.json", "plan": "partial"} for name in JOURNEYS]
    (out / "affected.json").write_text(json.dumps({"repository": "", "books": books}), encoding="utf-8")
    printed[-1] = f"written: {out / 'web-affected.json'}"
    return subprocess.CompletedProcess(argv, 0, "\n".join(printed), "")


@pytest.mark.parametrize("service", sorted(JOURNEYS))
def test_a_service_plays_the_journeys_of_its_own_book(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service: str) -> None:
    for name in JOURNEYS:
        folder = repo / "services" / name
        folder.mkdir(parents=True)
        (folder / "service.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(nodes, "run_tool", _affected)

    plan = nodes.book_plan(logging.getLogger("t"), service, str(tmp_path / "spec"), story_slug="s-1", story_id="S-1", repo_dir=str(repo))

    assert plan.exit_code == 0, plan.output
    assert plan.by_journey == [JOURNEYS[service]], plan


@pytest.mark.parametrize("service", sorted(JOURNEYS))
def test_the_catch_up_selection_reads_the_book_it_asked_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service: str) -> None:
    monkeypatch.setattr(book_gates, "head_sha", lambda _app: "abc1234")
    monkeypatch.setattr(book_gates, "run_tool", _affected)

    selection = book_gates.python_book_affected(logging.getLogger("t"), tmp_path, f"services.{service}", tmp_path, tmp_path / "out")

    assert selection.journeys == (JOURNEYS[service],), selection
