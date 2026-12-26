"""The lap's clone check is replaced by a recording stand-in, so each flow test stays offline."""
from __future__ import annotations

import logging
from dataclasses import replace
from collections.abc import Callable
from pathlib import Path
from typing import Any
import subprocess

import pytest
from workhorse.pyflow import Done, Workflow
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec

from _epics import epics_root
from coder.dev.story import EPIC, STORY, STORY_MD
from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.dev import gates
from workhorse_workflows.coder.qa.value import BookPlay
from workhorse_workflows.coder.role.result import GateFinding
from workhorse_workflows.coder.dev.value import CheckSet, CopyCheck, DispatchEntry


class CopyStandIn:
    """A `check_copies` node that answers one canned result and records each lap's call."""

    def __init__(self) -> None:
        self.result = CopyCheck()
        self.calls: list[dict[str, Any]] = []
        self.then = CopyCheck()

        def check_copies(
            logger: logging.Logger,
            roots: list[str],
            story_slug: str = "",
            story_id: str = "",
            library_dirs: tuple[str, ...] = (),
        ) -> CopyCheck:
            self.calls.append({"roots": list(roots), "story_slug": story_slug, "story_id": story_id})
            answer, self.result = self.result, self.then
            return answer

        setattr(check_copies, NODE_ATTR, replace(node_spec(gates.check_copies), fn=check_copies))
        self.node = check_copies

    def finds(self, target: str, cwd: str) -> None:
        self.result = CopyCheck(
            findings=[GateFinding(target=target, issue="a copy", repair="extract it")], cwd=cwd
        )


@pytest.fixture(autouse=True)
def copies(monkeypatch: pytest.MonkeyPatch) -> CopyStandIn:
    stand_in = CopyStandIn()
    monkeypatch.setattr(gates, "check_copies", stand_in.node)
    return stand_in


class CheckSetStandIn:
    """A `resolve_check_set` node that answers the dispatch it was given and records each call."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.added: list[DispatchEntry] = []

        def resolve_check_set(
            logger: logging.Logger,
            dispatch: tuple[DispatchEntry, ...],
            story_slug: str = "",
            story_id: str = "",
            repo_dir: str = "",
            workspace: str = "",
        ) -> CheckSet:
            self.calls.append(
                {"dispatch": list(dispatch), "story_slug": story_slug, "story_id": story_id}
            )
            return CheckSet(checks=[*dispatch, *self.added])

        setattr(
            resolve_check_set,
            NODE_ATTR,
            replace(node_spec(gates.resolve_check_set), fn=resolve_check_set),
        )
        self.node = resolve_check_set

    def adds(self, entry: DispatchEntry) -> None:
        self.added.append(entry)


@pytest.fixture(autouse=True)
def check_set(monkeypatch: pytest.MonkeyPatch) -> CheckSetStandIn:
    stand_in = CheckSetStandIn()
    monkeypatch.setattr(gates, "resolve_check_set", stand_in.node)
    return stand_in


class BookCheckStandIn:
    def __init__(self) -> None:
        self.result = BookPlay(exit_code=0, output="")
        self.then = BookPlay(exit_code=0, output="")
        self.calls: list[dict[str, Any]] = []

        def book_check(
            logger: logging.Logger,
            service: str,
            repo_dir: str = "",
            workspace: str = "",
            story: str = "",
            story_slug: str = "",
            ask: Any = None,
        ) -> BookPlay:
            self.calls.append({"service": service, "story": story, "story_slug": story_slug})
            answer, self.result = self.result, self.then
            return answer

        setattr(book_check, NODE_ATTR, replace(node_spec(dev_module.book_check), fn=book_check))
        self.node = book_check

    def fails(self, output: str, exit_code: int = 1) -> None:
        self.result = BookPlay(exit_code=exit_code, output=output)


@pytest.fixture(autouse=True)
def book_checks(monkeypatch: pytest.MonkeyPatch) -> BookCheckStandIn:
    stand_in = BookCheckStandIn()
    monkeypatch.setattr(dev_module, "book_check", stand_in.node)
    return stand_in


@pytest.fixture
def docs(
    repo: Path,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> Path:
    """The docs repo, carrying one epic with one story and a book for each service it names, committed so the tree starts clean."""
    write(
        epics_root() / EPIC / "epic.md",
        f"---\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n"
        f"### {STORY}\n\n- title: Story {STORY}\n",
    )
    write(epics_root() / EPIC / "stories" / STORY / "story.md", STORY_MD)
    for service in ("api", "web"):
        write(repo / "services" / service / "service.py", "SERVICE = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Plan one epic", "--allow-empty")
    return repo


@pytest.fixture
def workspace(tmp_path: Path, docs: Path, named_repo: Callable[[str, Path], Path]) -> dict[str, Path]:
    """One real code repo and the named workspace that lists it, outside the docs tree."""
    return {"api": named_repo("api", tmp_path / "ws")}


class ResolveStandIn:
    """A `Resolve` that records each question and the mode it was asked in, and answers one canned text."""

    def __init__(self) -> None:
        self.answer = "settled by the operator"
        self.asked: list[Any] = []
        self.modes: list[str] = []
        outer = self

        class Resolve(Workflow):
            ask: Any = None
            operator_mode: str = ""

            def start(self) -> Done:
                outer.asked.append(self.ask)
                outer.modes.append(self.operator_mode)
                return Done(outer.answer)

        self.flow = Resolve


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> ResolveStandIn:
    stand_in = ResolveStandIn()
    monkeypatch.setattr(dev_module, "Resolve", stand_in.flow)
    return stand_in
