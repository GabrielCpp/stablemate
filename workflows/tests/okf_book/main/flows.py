"""A python book flow bound to a scripted agent, and a stand-in for the book's own commands."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from _workspace import Workspace, lay_out, name_members, run_git
from workhorse.pyflow.engine import Engine
from workhorse_workflows.okf_book.shared import book_gates
from workhorse_workflows.okf_book.main.python_book_flow import WritePythonBook

from okf_book.support import FIX_COMMIT_NODE, Reply, ScriptedRunner, git, run_env


THREE_LAYER = 'service = Service("ledger", about="Keeps the ledger.", app="ledger")\n'


def build_flow(tmp_path: Path, replies: dict[str, Reply] | None = None, kind: str = "cli", history: str = "") -> tuple[WritePythonBook, ScriptedRunner]:
    runner = ScriptedRunner(replies or {})
    env = run_env(tmp_path / "runs", runner)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "agents.yml").write_text("book:\n  home: repo\n", encoding="utf-8")
    flow = WritePythonBook(repo_dir=str(repo), service="ledger", kind=kind, source_folder="ledger", format_history=history)
    flow._bind(Engine(env))  # pyright: ignore[reportPrivateUsage]
    return flow, runner


def missing_printed(unnamed: list[str]) -> str:
    named = "## What the book names\n- ledger/home.py: Home (screen)\n"
    left = "\n## Left out by the book\n- *.css: 2 files\n"
    return f"{named}\n## Files no element names\n" + "".join(f"- {path}\n" for path in unnamed) + left + f"\n{len(unnamed)} of 9 files are in no element and under no ignore pattern\n"


def book_exits(
    monkeypatch: pytest.MonkeyPatch, red_module: str = "", unnamed: list[str] | None = None, printed: str = "", **codes: int
) -> list[list[str]]:
    seen: list[list[str]] = []

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        seen.append(argv)
        verb, module = argv[3], argv[4]
        code = codes.get(verb, 0) if module == red_module or not red_module else 0
        said = missing_printed(unnamed) if verb == "missing" and unnamed is not None else f"{verb} said cell 7 differs"
        said = printed if verb == "missing" and printed else said
        return subprocess.CompletedProcess(argv, code, stdout=said, stderr="")

    monkeypatch.setattr(book_gates, "run_tool", _run)
    return seen


def read_and_clean(flow: WritePythonBook) -> None:
    """The findings of one reader who found no hole in the book."""
    folder = flow.run_dir / "audits"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text('{"holes": []}', encoding="utf-8")


def written_book(flow: WritePythonBook) -> Path:
    """The flow's repo with one commit, the ledger book's service file and a scratch file beside it, both uncommitted."""
    repo = flow.root
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("app\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "chore: start")
    (repo / "services/ledger").mkdir(parents=True)
    (repo / "services/ledger/service.py").write_text(THREE_LAYER, encoding="utf-8")
    (repo / "scratch.txt").write_text("not the book\n", encoding="utf-8")
    return repo


def fixing_flow(tmp_path: Path) -> tuple[WritePythonBook, ScriptedRunner]:
    """A flow over a written book whose fix turn for a refused commit says it repaired it."""
    flow, runner = build_flow(tmp_path, {FIX_COMMIT_NODE: lambda _args: {"fixed": "repaired it", "blocked": ""}})
    _ = written_book(flow)
    return flow, runner


def workspace_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: dict[str, Reply] | None = None) -> tuple[WritePythonBook, ScriptedRunner, Workspace]:
    laid = lay_out(tmp_path, run_git)
    name_members(tmp_path, monkeypatch, laid)
    runner = ScriptedRunner(replies or {})
    flow = WritePythonBook(repo_dir=str(laid.api), service="ledger", kind="cli", source_folder="ledger")
    flow._bind(Engine(run_env(tmp_path / "runs", runner)))  # pyright: ignore[reportPrivateUsage]
    return flow, runner, laid
