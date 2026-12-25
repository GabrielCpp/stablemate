"""A flow over a real repository, a scripted owner, and a stand-in for the book's own commands."""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from workhorse.pyflow import Await, Continue, Done
from workhorse.pyflow.engine import Engine
from workhorse_workflows.okf_book.flow import KeepBooks
from workhorse_workflows.okf_book.models import BooksKept
from workhorse_workflows.okf_book.nodes import commands

from okf_book.support import Reply, ScriptedRunner, git, install_book_skill, run_env

LAYERED = "from ostler.words import *\n\n\nclass Ledger(Service):\n    \"\"\"Keeps the ledger.\"\"\"\n"
OLDER = 'service = Service("ledger", about="Keeps the ledger.", app="ledger")\n'
OWNER = "keep-book"
GREEN = (0, "")

Step = Continue[...] | Await[...] | Done
Said = dict[str, list[tuple[int, str]]]


def repository(tmp_path: Path, services: str = "ledger") -> Path:
    """A repository of one commit that keeps its books beside its code and lists `services`."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    _ = (repo / "agents.yml").write_text(f"book:\n  home: repo\n  services: [{services}]\n", encoding="utf-8")
    _ = (repo / "app.py").write_text("print('ledger')\n", encoding="utf-8")
    git(repo, "add", "agents.yml", "app.py")
    git(repo, "commit", "-q", "-m", "chore: start")
    return repo


def write_book(repo: Path, text: str = LAYERED, service: str = "ledger") -> Path:
    folder = repo / "services" / service
    folder.mkdir(parents=True, exist_ok=True)
    _ = (folder / "service.py").write_text(text, encoding="utf-8")
    return folder


def commit_all(repo: Path) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "docs: keep the book")


def book_says(monkeypatch: pytest.MonkeyPatch, unrun: str = "", **said: list[tuple[int, str]]) -> list[str]:
    """The book's commands answer with each pair in turn, then with green. The list returned holds the verbs asked. A play leaves `unrun` as the code no step ran."""
    asked: list[str] = []
    left: Said = {verb: list(answers) for verb, answers in said.items()}

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        verb = argv[3]
        asked.append(verb)
        if verb == "run" and unrun:
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            _ = (out / "ledger-not-run.txt").write_text(unrun, encoding="utf-8")
        code, text = left[verb].pop(0) if left.get(verb) else GREEN
        return subprocess.CompletedProcess(argv, code, stdout=text, stderr="")

    monkeypatch.setattr(commands, "run_tool", _run)
    return asked


def lists(args: dict[str, object], area: str = "shared", ids: tuple[str, ...] = ("pay",), files: tuple[str, ...] = ("app.py",)) -> None:
    """A reader of the code lists `ids` as the behaviours of one area."""
    folder = Path(str(args["behaviours"]))
    folder.mkdir(parents=True, exist_ok=True)
    told = [{"id": each, "what": f"it does {each}", "source": "app.py::pay"} for each in ids]
    _ = (folder / f"{area}.json").write_text(json.dumps({"files": files, "behaviours": told}), encoding="utf-8")


def findings(args: dict[str, object], *holes: dict[str, str], area: str = "shared", settled: dict[str, str] | None = None) -> None:
    """The next reader of an area writes `holes` and what it found settled."""
    folder = Path(str(args["audits"])) / area
    folder.mkdir(parents=True, exist_ok=True)
    number = len(list(folder.glob("*.json"))) + 1
    told = {"holes": holes, "settled": {"pay": "service.py"} if settled is None else settled}
    _ = (folder / f"{number}.json").write_text(json.dumps(told), encoding="utf-8")


def writes(repo: Path, status: str = "done", unplayable: str = "", read: bool = True) -> Reply:
    """An owner that writes the book, has it read, and ends with `status`."""

    def _turn(args: dict[str, object]) -> dict[str, object]:
        _ = write_book(repo, service=str(args["service"]))
        if read:
            lists(args)
            findings(args)
        return {"status": status, "said": "what I did", "unplayable": unplayable}

    return _turn


def keeper(tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, owner: Reply) -> tuple[KeepBooks, ScriptedRunner]:
    if not (tmp_path / "home").exists():
        install_book_skill(tmp_path / "home", monkeypatch)
    runner = ScriptedRunner({OWNER: owner})
    flow = KeepBooks(repo_dir=str(repo))
    flow._bind(Engine(run_env(tmp_path / "runs", runner)))  # pyright: ignore[reportPrivateUsage]
    return flow, runner


def walk(flow: KeepBooks, step: Step | None = None) -> Done | Await[...]:
    """Follow the run from `step`, or from its start, to its end or its first question."""
    at: Step = step or flow.start()
    while isinstance(at, Continue):
        at = advance(flow, at)
    return at


def advance(flow: KeepBooks, step: Continue[...] | Await[...]) -> Step:
    state = cast("Callable[..., Step]", getattr(flow, step.state))
    return state(**step.params)


def kept(end: Done | Await[...]) -> BooksKept:
    assert isinstance(end, Done), end
    assert isinstance(end.result, BooksKept)
    return end.result


def question_of(end: Done | Await[...]) -> str:
    assert isinstance(end, Await), end
    params = cast("dict[str, object]", end.params)
    return str(params["question"])
